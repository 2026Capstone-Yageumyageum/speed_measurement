(function () {
  const root = document.querySelector("[data-speed-lab]");
  if (!root) {
    return;
  }

  const expName = root.dataset.expName;
  const frameUrlTemplate = root.dataset.frameUrlTemplate;
  const frameCount = Number(root.dataset.frameCount || 0);
  const initialFps = Number(root.dataset.inputFps || 60);
  const detectedFps = Number(root.dataset.detectedFps || 0);

  const frameASlider = document.getElementById("frame-a-slider");
  const frameBSlider = document.getElementById("frame-b-slider");
  const frameALabel = document.getElementById("frame-a-label");
  const frameBLabel = document.getElementById("frame-b-label");
  const frameACanvas = document.getElementById("frame-a-canvas");
  const frameBCanvas = document.getElementById("frame-b-canvas");
  const frameACtx = frameACanvas.getContext("2d");
  const frameBCtx = frameBCanvas.getContext("2d");
  const tofReleaseFrame = document.getElementById("tof-release-frame");
  const tofArrivalFrame = document.getElementById("tof-arrival-frame");
  const tofTargetDistance = document.getElementById("tof-target-distance");
  const tofReleaseExtension = document.getElementById("tof-release-extension");
  const tofFps = document.getElementById("tof-fps");
  const useDetectedFpsButton = document.getElementById("use-detected-fps");
  const tofNote = document.getElementById("tof-note");
  const autoDetectFramesButton = document.getElementById("auto-detect-frames");
  const autoFrameResult = document.getElementById("auto-frame-result");
  const saveExperimentSettingsButton = document.getElementById("save-experiment-settings");
  const saveTofMeasurementButton = document.getElementById("save-tof-measurement");
  const tofConfidencePill = document.getElementById("tof-confidence-pill");
  const tofSpeedPreview = document.getElementById("tof-speed-preview");
  const tofErrorPreview = document.getElementById("tof-error-preview");
  const tofFrameDeltaPreview = document.getElementById("tof-frame-delta-preview");
  const tofDistancePreview = document.getElementById("tof-distance-preview");
  const tofStatus = document.getElementById("tof-status");
  const tofWarningList = document.getElementById("tof-warning-list");
  const tofRunTableBody = document.getElementById("tof-run-table-body");
  const emptyTofRuns = document.getElementById("empty-tof-runs");
  const tofRunTableWrap = document.getElementById("tof-run-table-wrap");
  const metaInputFps = document.getElementById("meta-input-fps");
  const metaTargetDistance = document.getElementById("meta-target-distance");
  const metaReleaseExtension = document.getElementById("meta-release-extension");

  const state = {
    releaseFrame: Number(frameASlider.value || 0),
    arrivalFrame: Number(frameBSlider.value || 0),
    releaseImage: null,
    arrivalImage: null,
  };

  function frameUrl(frameIndex) {
    return frameUrlTemplate.replace("__FRAME__", String(frameIndex));
  }

  function clampFrame(value) {
    const maxFrame = Math.max(0, frameCount - 1);
    const parsed = Number(value);
    if (!Number.isFinite(parsed)) {
      return 0;
    }
    return Math.max(0, Math.min(maxFrame, Math.round(parsed)));
  }

  function loadCanvasImage(which, frameIndex) {
    const image = new Image();
    image.onload = function () {
      if (which === "release") {
        state.releaseImage = image;
        drawCanvas("release");
      } else {
        state.arrivalImage = image;
        drawCanvas("arrival");
      }
    };
    image.src = frameUrl(frameIndex) + "?t=" + Date.now();
  }

  function drawCanvas(which) {
    const canvas = which === "release" ? frameACanvas : frameBCanvas;
    const ctx = which === "release" ? frameACtx : frameBCtx;
    const image = which === "release" ? state.releaseImage : state.arrivalImage;
    if (!ctx) {
      return;
    }

    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.fillStyle = "#f4ece1";
    ctx.fillRect(0, 0, canvas.width, canvas.height);

    if (!image) {
      return;
    }

    const imageRatio = image.width / image.height;
    const canvasRatio = canvas.width / canvas.height;
    let drawWidth = canvas.width;
    let drawHeight = canvas.height;
    let offsetX = 0;
    let offsetY = 0;

    if (imageRatio > canvasRatio) {
      drawHeight = canvas.width / imageRatio;
      offsetY = (canvas.height - drawHeight) / 2;
    } else {
      drawWidth = canvas.height * imageRatio;
      offsetX = (canvas.width - drawWidth) / 2;
    }
    ctx.drawImage(image, offsetX, offsetY, drawWidth, drawHeight);
  }

  function syncLabels() {
    frameALabel.textContent = "Frame " + state.releaseFrame;
    frameBLabel.textContent = "Frame " + state.arrivalFrame;
  }

  function setReleaseFrame(value) {
    state.releaseFrame = clampFrame(value);
    frameASlider.value = String(state.releaseFrame);
    tofReleaseFrame.value = String(state.releaseFrame);
    syncLabels();
    loadCanvasImage("release", state.releaseFrame);
    updateTofPreview();
  }

  function setArrivalFrame(value) {
    state.arrivalFrame = clampFrame(value);
    frameBSlider.value = String(state.arrivalFrame);
    tofArrivalFrame.value = String(state.arrivalFrame);
    syncLabels();
    loadCanvasImage("arrival", state.arrivalFrame);
    updateTofPreview();
  }

  function updateTofPreview() {
    const releaseFrame = Number(tofReleaseFrame.value || 0);
    const arrivalFrame = Number(tofArrivalFrame.value || 0);
    const targetDistance = Number(tofTargetDistance.value || 0);
    const releaseExtension = Number(tofReleaseExtension.value || 0);
    const fps = Number(tofFps.value || initialFps);
    const frameDelta = arrivalFrame - releaseFrame;
    const effectiveDistance = targetDistance - releaseExtension;

    tofFrameDeltaPreview.textContent = frameDelta > 0 ? String(frameDelta) : "-";
    tofDistancePreview.textContent = effectiveDistance > 0 ? effectiveDistance.toFixed(2) + " m" : "-";

    if (frameDelta <= 0 || effectiveDistance <= 0 || fps <= 0) {
      tofSpeedPreview.textContent = "-";
      tofErrorPreview.textContent = "-";
      return;
    }

    const timeSec = frameDelta / fps;
    const speedKmh = (effectiveDistance / timeSec) * 3.6;
    tofSpeedPreview.textContent = speedKmh.toFixed(2) + " km/h";

    if (frameDelta > 1) {
      const lower = (effectiveDistance / ((frameDelta + 1) / fps)) * 3.6;
      const upper = (effectiveDistance / ((frameDelta - 1) / fps)) * 3.6;
      tofErrorPreview.textContent = lower.toFixed(2) + " - " + upper.toFixed(2) + " km/h";
    } else {
      tofErrorPreview.textContent = speedKmh.toFixed(2) + " km/h";
    }
  }

  async function saveTofMeasurement() {
    const payload = {
      release_frame: tofReleaseFrame.value,
      arrival_frame: tofArrivalFrame.value,
      target_distance_m: tofTargetDistance.value,
      release_extension_m: tofReleaseExtension.value,
      input_fps: tofFps.value,
      note: tofNote.value.trim(),
    };

    tofStatus.textContent = "TOF 측정을 저장하는 중입니다...";
    saveTofMeasurementButton.disabled = true;
    try {
      const response = await fetch("/experiments/" + expName + "/tof-measurements", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify(payload),
      });
      const result = await response.json();
      if (!response.ok || !result.ok) {
        throw new Error(result.error || "TOF 측정을 저장하지 못했습니다.");
      }
      renderTofRun(result.tof_run);
      prependTofRunRow(result.tof_run);
      tofStatus.textContent = "TOF 측정을 저장했습니다: " + Number(result.tof_run.speed_kmh).toFixed(2) + " km/h";
    } catch (error) {
      tofStatus.textContent = error.message;
    } finally {
      saveTofMeasurementButton.disabled = false;
    }
  }

  async function autoDetectFrames() {
    const payload = {
      input_fps: tofFps.value,
      target_distance_m: tofTargetDistance.value,
      release_extension_m: tofReleaseExtension.value,
    };

    tofStatus.textContent = "릴리즈/도착 프레임을 자동 탐지하는 중입니다...";
    autoDetectFramesButton.disabled = true;
    try {
      const response = await fetch("/experiments/" + expName + "/auto-frames", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify(payload),
      });
      const result = await response.json();
      if (!response.ok || !result.ok) {
        throw new Error(result.error || "프레임 자동 탐지에 실패했습니다.");
      }
      setReleaseFrame(result.detection.release_frame);
      setArrivalFrame(result.detection.arrival_frame);
      renderAutoFrameDetection(result.detection);
      tofStatus.textContent =
        "자동 탐지 완료: Frame " + result.detection.release_frame + " → " + result.detection.arrival_frame;
    } catch (error) {
      tofStatus.textContent = error.message;
    } finally {
      autoDetectFramesButton.disabled = false;
    }
  }

  async function saveExperimentSettings() {
    const payload = {
      input_fps: tofFps.value,
      target_distance_m: tofTargetDistance.value,
      release_extension_m: tofReleaseExtension.value,
    };

    tofStatus.textContent = "실험 기준값을 저장하는 중입니다...";
    saveExperimentSettingsButton.disabled = true;
    try {
      const response = await fetch("/experiments/" + expName + "/settings", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify(payload),
      });
      const result = await response.json();
      if (!response.ok || !result.ok) {
        throw new Error(result.error || "실험 기준값을 저장하지 못했습니다.");
      }
      renderSettings(result.settings);
      tofStatus.textContent = "실험 기준값을 저장했습니다.";
    } catch (error) {
      tofStatus.textContent = error.message;
    } finally {
      saveExperimentSettingsButton.disabled = false;
    }
  }

  function renderSettings(settings) {
    if (metaInputFps) {
      metaInputFps.textContent = Number(settings.input_fps).toFixed(2);
    }
    if (metaTargetDistance) {
      metaTargetDistance.textContent = Number(settings.target_distance_m).toFixed(2) + " m";
    }
    if (metaReleaseExtension) {
      metaReleaseExtension.textContent = Number(settings.release_extension_m).toFixed(2) + " m";
    }
  }

  function renderAutoFrameDetection(detection) {
    if (!autoFrameResult) {
      return;
    }
    const warnings = (detection.warnings || [])
      .map(function (warning) {
        return "<p class=\"warning-item\">" + escapeHtml(warning) + "</p>";
      })
      .join("");
    autoFrameResult.innerHTML = [
      "<strong>자동 탐지 결과</strong>",
      "<p class=\"status-copy\">릴리즈 Frame " +
        detection.release_frame +
        " / 도착 Frame " +
        detection.arrival_frame +
        " / 비행 " +
        detection.frame_delta +
        "프레임</p>",
      "<p class=\"status-copy\">신뢰도: " +
        escapeHtml(confidenceLabel(detection.confidence)) +
        " / 예상 범위: " +
        detection.gap_min_frame +
        " - " +
        detection.gap_max_frame +
        "프레임</p>",
      warnings ? "<div class=\"warning-list\">" + warnings + "</div>" : "",
    ].join("");
  }

  function renderTofRun(tofRun) {
    tofSpeedPreview.textContent = Number(tofRun.speed_kmh).toFixed(2) + " km/h";
    tofErrorPreview.textContent =
      Number(tofRun.speed_kmh_lower_1f).toFixed(2) + " - " + Number(tofRun.speed_kmh_upper_1f).toFixed(2) + " km/h";
    tofFrameDeltaPreview.textContent = String(tofRun.frame_delta);
    tofDistancePreview.textContent = Number(tofRun.effective_distance_m).toFixed(2) + " m";
    tofConfidencePill.textContent = confidenceLabel(tofRun.confidence);
    tofConfidencePill.dataset.confidence = tofRun.confidence;

    tofWarningList.innerHTML = "";
    (tofRun.warnings || []).forEach(function (warning) {
      const item = document.createElement("p");
      item.className = "warning-item";
      item.textContent = warning;
      tofWarningList.appendChild(item);
    });
  }

  function confidenceLabel(confidence) {
    if (confidence === "high") {
      return "신뢰도 높음";
    }
    if (confidence === "medium") {
      return "신뢰도 보통";
    }
    if (confidence === "low") {
      return "신뢰도 낮음";
    }
    return "대기";
  }

  function prependTofRunRow(tofRun) {
    if (emptyTofRuns) {
      emptyTofRuns.classList.add("is-hidden");
    }
    if (tofRunTableWrap) {
      tofRunTableWrap.classList.remove("is-hidden");
    }
    if (!tofRunTableBody) {
      return;
    }

    const row = document.createElement("tr");
    row.innerHTML = [
      "<td>" + escapeHtml(tofRun.created_at) + "</td>",
      "<td>" + tofRun.release_frame + " → " + tofRun.arrival_frame + "</td>",
      "<td>" + Number(tofRun.effective_distance_m).toFixed(2) + " m</td>",
      "<td>" + Number(tofRun.time_sec).toFixed(4) + " s</td>",
      "<td>" + escapeHtml(confidenceLabel(tofRun.confidence)) + "</td>",
      "<td><strong>" + Number(tofRun.speed_kmh).toFixed(2) + " km/h</strong></td>",
      "<td>" + Number(tofRun.speed_kmh_lower_1f).toFixed(2) + " - " + Number(tofRun.speed_kmh_upper_1f).toFixed(2) + "</td>",
    ].join("");
    tofRunTableBody.prepend(row);
  }

  function escapeHtml(value) {
    return String(value)
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;");
  }

  frameASlider.addEventListener("input", function () {
    setReleaseFrame(frameASlider.value);
  });

  frameBSlider.addEventListener("input", function () {
    setArrivalFrame(frameBSlider.value);
  });

  tofReleaseFrame.addEventListener("input", function () {
    setReleaseFrame(tofReleaseFrame.value);
  });

  tofArrivalFrame.addEventListener("input", function () {
    setArrivalFrame(tofArrivalFrame.value);
  });

  tofTargetDistance.addEventListener("input", updateTofPreview);
  tofReleaseExtension.addEventListener("input", updateTofPreview);
  tofFps.addEventListener("input", updateTofPreview);
  if (useDetectedFpsButton) {
    useDetectedFpsButton.addEventListener("click", function () {
      if (detectedFps > 0) {
        tofFps.value = detectedFps.toFixed(2);
        updateTofPreview();
        tofStatus.textContent = "감지 FPS " + detectedFps.toFixed(2) + "를 적용했습니다.";
      }
    });
  }
  autoDetectFramesButton.addEventListener("click", autoDetectFrames);
  saveExperimentSettingsButton.addEventListener("click", saveExperimentSettings);
  saveTofMeasurementButton.addEventListener("click", saveTofMeasurement);

  syncLabels();
  if (frameCount > 0) {
    loadCanvasImage("release", state.releaseFrame);
    loadCanvasImage("arrival", state.arrivalFrame);
  }
  updateTofPreview();
})();
