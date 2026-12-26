const imageInput = document.querySelector("#food-image");
const imagePreview = document.querySelector("#image-preview");
const boxStage = document.querySelector("#box-stage");
const boxCanvas = document.querySelector("#box-canvas");
const boxToolbar = document.querySelector("#box-toolbar");
const boxCountLabel = document.querySelector("#box-count-label");
const undoBoxButton = document.querySelector("#undo-box-button");
const clearBoxesButton = document.querySelector("#clear-boxes-button");
const uploadPlaceholder = document.querySelector("#upload-placeholder");
const uploadArea = document.querySelector("#upload-area");
const imageStatus = document.querySelector("#image-status");
const cameraButton = document.querySelector("#camera-button");
const analyzeImageButton = document.querySelector("#analyze-image-button");
const emptyState = document.querySelector("#empty-state");
const loadingState = document.querySelector("#loading-state");
const analysisContent = document.querySelector("#analysis-content");
const thaliContent = document.querySelector("#thali-content");
const thaliItemsContainer = document.querySelector("#thali-items");
const calculateThaliButton = document.querySelector("#calculate-thali-button");
const thaliTotals = document.querySelector("#thali-totals");
const analysisForm = document.querySelector("#analysis-form");
const prepareImageButton = document.querySelector("#prepare-image-button");
const estimatedPreview = document.querySelector("#estimated-preview");
const confirmedResult = document.querySelector("#confirmed-result");
const recognitionSuggestionGroup = document.querySelector("#recognition-suggestion-group");
const suggestionChips = document.querySelector("#suggestion-chips");
const recognitionSuggestions = document.querySelector("#recognition-suggestions");
const foodNameInput = document.querySelector("#food-name");
const gramsInput = document.querySelector("#portion-grams");
const gramsMinusBtn = document.querySelector("#grams-minus-btn");
const gramsPlusBtn = document.querySelector("#grams-plus-btn");
const confirmationCheck = document.querySelector("#confirmation-check");

const BOX_COLORS = [
  "#285d42",
  "#1f5f8b",
  "#b55400",
  "#7b3f98",
  "#b02a37",
  "#0f766e",
];

let selectedImageFile = null;
let drawnBoxes = [];
let activeDragStart = null;
let activeDragCurrent = null;
let highlightedBoxIndex = null;
let thaliItemStates = [];

function showStatus(message, isError = false) {
  imageStatus.textContent = message;
  imageStatus.hidden = false;
  imageStatus.classList.toggle("is-error", isError);
}

function clearStatus() {
  imageStatus.hidden = true;
  imageStatus.textContent = "";
  imageStatus.classList.remove("is-error");
}

function updateCalculateButton() {
  prepareImageButton.disabled =
    foodNameInput.value.trim() === "" ||
    gramsInput.value.trim() === "" ||
    !confirmationCheck.checked;
}

function requireConfirmation() {
  confirmationCheck.checked = false;
  updateCalculateButton();
}

function clearRecognitionSuggestions() {
  recognitionSuggestions.textContent = "";
  if (suggestionChips) {
    suggestionChips.textContent = "";
  }
  recognitionSuggestionGroup.hidden = true;
  if (estimatedPreview) {
    estimatedPreview.hidden = true;
    estimatedPreview.textContent = "";
    estimatedPreview.classList.remove("is-unavailable");
  }
  if (confirmedResult) {
    confirmedResult.hidden = true;
    confirmedResult.textContent = "";
    confirmedResult.classList.remove("is-unavailable");
  }
}

function renderSuggestionChips(container, suggestions, selectedName, onSelect) {
  if (!container) return;
  container.textContent = "";
  suggestions.forEach((item) => {
    const chip = document.createElement("button");
    chip.type = "button";
    chip.className = "chip-btn";
    const isLow =
      item.low_confidence === true ||
      (Number.isFinite(item.confidence) && item.confidence < 0.35);
    if (isLow) chip.classList.add("is-low-confidence");
    if (selectedName && item.name === selectedName) chip.classList.add("is-selected");
    const pct = Number.isFinite(item.confidence)
      ? ` ${Math.round(item.confidence * 100)}%`
      : "";
    chip.textContent = `${item.name}${pct}${isLow ? " (low)" : ""}`;
    chip.addEventListener("click", () => {
      container.querySelectorAll(".chip-btn").forEach((b) => b.classList.remove("is-selected"));
      chip.classList.add("is-selected");
      onSelect(item.name);
    });
    container.append(chip);
  });
}

function adjustGramsInput(inputEl, delta) {
  const current = Number(inputEl.value) || 0;
  const next = Math.min(5000, Math.max(1, current + delta));
  inputEl.value = next;
  inputEl.dispatchEvent(new Event("input", {bubbles: true}));
}

async function fetchEstimatePreview(foodName, grams, targetElement) {
  if (!targetElement || !foodName.trim() || !Number.isFinite(grams) || grams < 1 || grams > 5000) {
    return;
  }
  try {
    const res = await fetch("/api/nutrition/calculate", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({food_name: foodName, grams}),
    });
    const preview = await res.json();
    if (res.ok) {
      renderEstimateBox(targetElement, {
        status: "estimated",
        grams,
        serving_unit: "selected weight",
        food: preview.food,
        nutrients: preview.nutrients,
        source: preview.source,
        note: "Unconfirmed preview for entered portion.",
      });
    } else {
      renderEstimateBox(targetElement, {status: "unavailable", message: preview.error});
    }
  } catch (_err) {
    // Ignore preview errors; explicit Calculate remains available.
  }
}

function fmtMacro(val, unit) {
  const num = Number(val);
  if (!Number.isFinite(num)) return `0 ${unit}`;
  return `${Number(num.toFixed(1))} ${unit}`;
}

function renderNutritionCard(element, {title, badgeText, isConfirmed, nutrients, metaText}) {
  element.hidden = false;
  element.classList.remove("is-unavailable");
  element.textContent = "";

  const header = document.createElement("div");
  header.className = "nutrition-header";
  const titleEl = document.createElement("span");
  titleEl.className = "nutrition-title";
  titleEl.textContent = title;
  const badge = document.createElement("span");
  badge.className = `badge-pill ${isConfirmed ? "is-confirmed" : "is-estimate"}`;
  badge.textContent = badgeText;
  header.append(titleEl, badge);

  const grid = document.createElement("div");
  grid.className = "macro-grid";
  const tiles = [
    ["Calories", fmtMacro(nutrients.calories_kcal, "kcal")],
    ["Protein", fmtMacro(nutrients.protein_g, "g")],
    ["Carbs", fmtMacro(nutrients.carbohydrates_g, "g")],
    ["Fat", fmtMacro(nutrients.fat_g, "g")],
    ["Fibre", fmtMacro(nutrients.fibre_g, "g")],
  ];
  tiles.forEach(([label, value]) => {
    const tile = document.createElement("div");
    tile.className = "macro-tile";
    const valEl = document.createElement("span");
    valEl.className = "macro-value";
    valEl.textContent = value;
    const lblEl = document.createElement("span");
    lblEl.className = "macro-label";
    lblEl.textContent = label;
    tile.append(valEl, lblEl);
    grid.append(tile);
  });

  const meta = document.createElement("div");
  meta.className = "nutrition-meta";
  meta.textContent = metaText;

  element.append(header, grid, meta);
}

function renderEstimateBox(element, estimate) {
  if (!element || !estimate) {
    return;
  }
  if (estimate.status === "estimated") {
    const resistantNote = estimate.food.fibre_includes_resistant_starch
      ? " Raw potato fibre includes resistant starch."
      : "";
    renderNutritionCard(element, {
      title: `${fmtMacro(estimate.grams, "g")} ${estimate.food.name}`,
      badgeText: `Estimated (${estimate.serving_unit})`,
      isConfirmed: false,
      nutrients: estimate.nutrients,
      metaText: `${estimate.note || "Reference serving estimate."}${resistantNote} Source: ${estimate.source.name}.`,
    });
  } else {
    element.hidden = false;
    element.classList.add("is-unavailable");
    element.textContent = estimate.message || "Nutrition data is not available.";
  }
}

function formatSuggestionLabel(item) {
  const isLowConfidence =
    item.low_confidence === true ||
    (Number.isFinite(item.confidence) && item.confidence < 0.35);
  const confidenceText = Number.isFinite(item.confidence)
    ? `${(item.confidence * 100).toFixed(1)}% model confidence`
    : "";
  const labelParts = [confidenceText, isLowConfidence ? "low confidence" : ""]
    .filter(Boolean)
    .join(", ");
  return labelParts ? `${item.name} (${labelParts})` : item.name;
}

function updateBoxToolbar() {
  if (!boxCountLabel || !undoBoxButton || !clearBoxesButton) {
    return;
  }
  const count = drawnBoxes.length;
  boxCountLabel.textContent =
    count === 0
      ? "0 boxes drawn (single-item mode)"
      : `${count} ${count === 1 ? "box" : "boxes"} drawn (multi-item mode)`;
  undoBoxButton.disabled = count === 0;
  clearBoxesButton.disabled = count === 0;
}

function syncBoxCanvasSize() {
  if (!boxCanvas || !imagePreview || boxStage.hidden) {
    return;
  }
  const width = imagePreview.clientWidth;
  const height = imagePreview.clientHeight;
  if (width > 0 && height > 0) {
    boxCanvas.width = width;
    boxCanvas.height = height;
  }
}

function renderBoxes() {
  if (!boxCanvas) {
    return;
  }
  syncBoxCanvasSize();
  const ctx = boxCanvas.getContext("2d");
  if (!ctx) {
    return;
  }
  ctx.clearRect(0, 0, boxCanvas.width, boxCanvas.height);

  drawnBoxes.forEach((box, idx) => {
    const color = BOX_COLORS[idx % BOX_COLORS.length];
    const x = box.x * boxCanvas.width;
    const y = box.y * boxCanvas.height;
    const w = box.width * boxCanvas.width;
    const h = box.height * boxCanvas.height;
    const isHighlighted = highlightedBoxIndex === idx;

    if (isHighlighted) {
      ctx.fillStyle = "rgba(40, 93, 66, 0.16)";
      ctx.fillRect(x, y, w, h);
    }

    ctx.strokeStyle = color;
    ctx.lineWidth = isHighlighted ? 4 : 2.5;
    ctx.strokeRect(x, y, w, h);

    ctx.fillStyle = color;
    const tag = `#${idx + 1}`;
    ctx.font = "bold 13px system-ui, sans-serif";
    const textWidth = ctx.measureText(tag).width;
    const tagHeight = 20;
    const tagY = y >= tagHeight ? y - tagHeight : y;
    ctx.fillRect(x, tagY, textWidth + 10, tagHeight);
    ctx.fillStyle = "#ffffff";
    ctx.fillText(tag, x + 5, tagY + 14);
  });

  if (activeDragStart && activeDragCurrent) {
    const x = Math.min(activeDragStart.x, activeDragCurrent.x) * boxCanvas.width;
    const y = Math.min(activeDragStart.y, activeDragCurrent.y) * boxCanvas.height;
    const w = Math.abs(activeDragCurrent.x - activeDragStart.x) * boxCanvas.width;
    const h = Math.abs(activeDragCurrent.y - activeDragStart.y) * boxCanvas.height;
    ctx.save();
    ctx.setLineDash([6, 4]);
    ctx.strokeStyle = "#285d42";
    ctx.lineWidth = 2;
    ctx.strokeRect(x, y, w, h);
    ctx.restore();
  }
}

function clearThaliResults() {
  thaliItemStates = [];
  if (thaliItemsContainer) {
    thaliItemsContainer.textContent = "";
  }
  if (thaliTotals) {
    thaliTotals.hidden = true;
    thaliTotals.textContent = "";
  }
  if (thaliContent) {
    thaliContent.hidden = true;
  }
  if (calculateThaliButton) {
    calculateThaliButton.disabled = true;
  }
}

function updateThaliCalculateButton() {
  if (!calculateThaliButton) {
    return;
  }
  if (thaliItemStates.length === 0) {
    calculateThaliButton.disabled = true;
    return;
  }
  calculateThaliButton.disabled = !thaliItemStates.every(
    (state) =>
      state.foodInput.value.trim() !== "" &&
      state.gramsInput.value.trim() !== "" &&
      state.confirmCheck.checked,
  );
}

function renderThaliRegions(regions) {
  clearThaliResults();
  if (!thaliContent || !thaliItemsContainer) {
    return;
  }

  regions.forEach((region, idx) => {
    const regionId = region.region_id ?? idx + 1;
    const color = BOX_COLORS[idx % BOX_COLORS.length];
    const card = document.createElement("div");
    card.className = "thali-item-card";
    card.style.borderLeftColor = color;

    const header = document.createElement("div");
    header.className = "thali-item-header";
    const badge = document.createElement("span");
    badge.className = "thali-item-badge";
    badge.textContent = `Item #${regionId}`;
    const meta = document.createElement("span");
    meta.className = "thali-item-meta";
    meta.textContent = region.crop
      ? `${region.crop.width}×${region.crop.height} px crop`
      : "Cropped region";
    header.append(badge, meta);
    card.append(header);

    const suggestions = Array.isArray(region.recognition?.items)
      ? region.recognition.items.filter(
        (item) => item && typeof item.name === "string" && item.name.trim() !== "",
      )
      : [];

    let selectEl = null;
    let chipsEl = null;
    if (suggestions.length > 0) {
      const sugGroup = document.createElement("div");
      sugGroup.className = "field-group";
      const sugLabel = document.createElement("label");
      sugLabel.htmlFor = `thali-suggestion-${regionId}`;
      sugLabel.textContent = "Model suggestions";
      chipsEl = document.createElement("div");
      chipsEl.className = "suggestion-chips";
      selectEl = document.createElement("select");
      selectEl.id = `thali-suggestion-${regionId}`;

      const isUncertain = region.recognition?.status !== "recognized";
      if (isUncertain) {
        const placeholder = document.createElement("option");
        placeholder.value = "";
        placeholder.textContent = "Select a low-confidence suggestion (optional)";
        selectEl.append(placeholder);
      }
      suggestions.forEach((item) => {
        const option = document.createElement("option");
        option.value = item.name;
        option.textContent = formatSuggestionLabel(item);
        selectEl.append(option);
      });
      if (isUncertain) {
        selectEl.value = "";
      } else {
        selectEl.value = suggestions[0].name;
      }
      sugGroup.append(sugLabel, chipsEl, selectEl);
      card.append(sugGroup);
    }

    const nameGroup = document.createElement("div");
    nameGroup.className = "field-group";
    const nameLabel = document.createElement("label");
    nameLabel.htmlFor = `thali-food-${regionId}`;
    nameLabel.textContent = "Food name";
    const foodInput = document.createElement("input");
    foodInput.id = `thali-food-${regionId}`;
    foodInput.type = "text";
    foodInput.setAttribute("list", "supported-foods-list");
    foodInput.placeholder = "Select or enter a food name";
    foodInput.autocomplete = "off";
    foodInput.value =
      region.recognition?.status === "recognized" && suggestions.length > 0
        ? suggestions[0].name
        : "";
    nameGroup.append(nameLabel, foodInput);
    card.append(nameGroup);

    const gramsGroup = document.createElement("div");
    gramsGroup.className = "field-group";
    const gramsLabel = document.createElement("label");
    gramsLabel.htmlFor = `thali-grams-${regionId}`;
    gramsLabel.textContent = "Portion size (grams)";
    const weightWrapper = document.createElement("div");
    weightWrapper.className = "weight-input";
    const minusBtn = document.createElement("button");
    minusBtn.type = "button";
    minusBtn.className = "weight-stepper";
    minusBtn.textContent = "-25 g";
    const gramsEl = document.createElement("input");
    gramsEl.id = `thali-grams-${regionId}`;
    gramsEl.type = "number";
    gramsEl.min = "1";
    gramsEl.max = "5000";
    gramsEl.step = "1";
    gramsEl.inputMode = "decimal";
    if (region.estimate?.status === "estimated") {
      gramsEl.value = region.estimate.grams;
    }
    const unitSpan = document.createElement("span");
    unitSpan.textContent = "grams";
    const plusBtn = document.createElement("button");
    plusBtn.type = "button";
    plusBtn.className = "weight-stepper";
    plusBtn.textContent = "+25 g";
    weightWrapper.append(minusBtn, gramsEl, unitSpan, plusBtn);
    gramsGroup.append(gramsLabel, weightWrapper);
    card.append(gramsGroup);

    const confirmLabel = document.createElement("label");
    confirmLabel.className = "confirmation-check";
    const confirmEl = document.createElement("input");
    confirmEl.type = "checkbox";
    const confirmText = document.createElement("span");
    confirmText.textContent = `I confirm Item #${regionId} food name and weight.`;
    confirmLabel.append(confirmEl, confirmText);
    card.append(confirmLabel);

    const resultBox = document.createElement("div");
    resultBox.className = "thali-item-result";
    resultBox.hidden = true;
    if (region.estimate) {
      renderEstimateBox(resultBox, region.estimate);
    }
    card.append(resultBox);

    const resetConfirm = () => {
      confirmEl.checked = false;
      resultBox.hidden = true;
      if (thaliTotals) {
        thaliTotals.hidden = true;
        thaliTotals.textContent = "";
      }
      updateThaliCalculateButton();
      const g = Number(gramsEl.value);
      if (foodInput.value.trim() && Number.isFinite(g) && g >= 1 && g <= 5000) {
        fetchEstimatePreview(foodInput.value, g, resultBox);
      }
    };

    if (selectEl) {
      if (chipsEl) {
        renderSuggestionChips(
          chipsEl,
          suggestions,
          region.recognition?.status === "recognized" ? suggestions[0].name : "",
          (picked) => {
            selectEl.value = picked;
            foodInput.value = picked;
            resetConfirm();
          },
        );
      }
      selectEl.addEventListener("change", () => {
        foodInput.value = selectEl.value;
        resetConfirm();
      });
    }
    minusBtn.addEventListener("click", () => adjustGramsInput(gramsEl, -25));
    plusBtn.addEventListener("click", () => adjustGramsInput(gramsEl, 25));
    foodInput.addEventListener("input", resetConfirm);
    gramsEl.addEventListener("input", resetConfirm);
    confirmEl.addEventListener("change", updateThaliCalculateButton);

    const setHighlight = (active) => {
      highlightedBoxIndex = active ? idx : null;
      card.classList.toggle("is-highlighted", active);
      renderBoxes();
    };
    card.addEventListener("mouseenter", () => setHighlight(true));
    card.addEventListener("mouseleave", () => setHighlight(false));
    card.addEventListener("focusin", () => setHighlight(true));
    card.addEventListener("focusout", () => setHighlight(false));

    thaliItemStates.push({
      regionId,
      foodInput,
      gramsInput: gramsEl,
      confirmCheck: confirmEl,
      resultBox,
    });
    thaliItemsContainer.append(card);
  });

  thaliContent.hidden = false;
  updateThaliCalculateButton();
}

function showSelectedImage(file) {
  if (!file || !file.type.startsWith("image/")) {
    selectedImageFile = null;
    drawnBoxes = [];
    analyzeImageButton.disabled = true;
    if (boxStage) boxStage.hidden = true;
    if (boxToolbar) boxToolbar.hidden = true;
    if (uploadPlaceholder) uploadPlaceholder.hidden = false;
    clearThaliResults();
    showStatus("Please select a valid image file.", true);
    return;
  }

  if (file.size > 10 * 1024 * 1024) {
    selectedImageFile = null;
    drawnBoxes = [];
    analyzeImageButton.disabled = true;
    if (boxStage) boxStage.hidden = true;
    if (boxToolbar) boxToolbar.hidden = true;
    if (uploadPlaceholder) uploadPlaceholder.hidden = false;
    clearThaliResults();
    showStatus("The selected image exceeds 10 MB.", true);
    return;
  }

  selectedImageFile = file;
  drawnBoxes = [];
  updateBoxToolbar();
  const reader = new FileReader();
  reader.onload = () => {
    imagePreview.src = reader.result;
    if (boxStage) boxStage.hidden = false;
    if (boxToolbar) boxToolbar.hidden = false;
    uploadPlaceholder.hidden = true;
    analyzeImageButton.disabled = false;
    emptyState.hidden = false;
    loadingState.hidden = true;
    analysisContent.hidden = true;
    clearThaliResults();
    foodNameInput.value = "";
    gramsInput.value = "";
    requireConfirmation();
    clearRecognitionSuggestions();
    requestAnimationFrame(() => renderBoxes());
    showStatus("Image ready. Draw boxes for multiple thali items, or click Analyze image directly for a single item.");
  };
  reader.onerror = () => {
    selectedImageFile = null;
    drawnBoxes = [];
    analyzeImageButton.disabled = true;
    showStatus("The image could not be read.", true);
  };
  reader.readAsDataURL(file);
}

if (imageInput) {
  imageInput.addEventListener("change", (event) => {
    imageInput.removeAttribute("capture");
    const [file] = event.target.files;
    showSelectedImage(file);
  });
}

if (cameraButton && imageInput) {
  cameraButton.addEventListener("click", () => {
    imageInput.setAttribute("capture", "environment");
    imageInput.click();
  });

  imageInput.addEventListener("cancel", () => {
    imageInput.removeAttribute("capture");
  });
}

if (analysisForm) {
  analysisForm.addEventListener("submit", async (event) => {
    event.preventDefault();

    if (!selectedImageFile) {
      showStatus("Select an image before analyzing it.", true);
      return;
    }

    const formData = new FormData();
    formData.append("food-image", selectedImageFile);
    if (drawnBoxes.length > 0) {
      formData.append("boxes", JSON.stringify(drawnBoxes));
    }

    analyzeImageButton.disabled = true;
    emptyState.hidden = true;
    loadingState.hidden = false;
    analysisContent.hidden = true;
    clearThaliResults();
    clearStatus();

    try {
      const response = await fetch("/api/analyze", {
        method: "POST",
        body: formData,
      });
      const data = await response.json();

      loadingState.hidden = true;
      analyzeImageButton.disabled = false;

      if (!response.ok) {
        if (drawnBoxes.length === 0) {
          analysisContent.hidden = false;
        } else {
          emptyState.hidden = false;
        }
        showStatus(data.error || "The image could not be processed.", true);
        return;
      }

      if (data.mode === "multi_item" && Array.isArray(data.regions)) {
        renderThaliRegions(data.regions);
        if (thaliTotals && data.estimated_totals && data.estimated_totals.calculated_count > 0) {
          const t = data.estimated_totals;
          renderNutritionCard(thaliTotals, {
            title: `Thali total (${t.calculated_count} of ${data.regions.length} items, ${fmtMacro(t.grams, "g")})`,
            badgeText: "Estimated (unconfirmed)",
            isConfirmed: false,
            nutrients: t.nutrients,
            metaText:
              "Estimated from reference serving sizes (not measured from the photo). Edit grams and check each confirmation box to lock in.",
          });
        }
        showStatus(
          `Processed ${data.regions.length} boxed items with reference portion estimates. Edit or confirm each item below.`,
        );
        return;
      }

      analysisContent.hidden = false;
      const suggestions = Array.isArray(data.recognition?.items)
        ? data.recognition.items.filter(
          (item) => item && typeof item.name === "string" && item.name.trim() !== "",
        )
        : [];

      if (suggestions.length > 0) {
        clearRecognitionSuggestions();
        const isUncertain = data.recognition?.status !== "recognized";
        if (isUncertain) {
          const placeholder = document.createElement("option");
          placeholder.value = "";
          placeholder.textContent = "Select a low-confidence suggestion (optional)";
          recognitionSuggestions.append(placeholder);
        }

        suggestions.forEach((item) => {
          const option = document.createElement("option");
          option.value = item.name;
          option.textContent = formatSuggestionLabel(item);
          recognitionSuggestions.append(option);
        });
        renderSuggestionChips(
          suggestionChips,
          suggestions,
          isUncertain ? "" : suggestions[0].name,
          (picked) => {
            recognitionSuggestions.value = picked;
            recognitionSuggestions.dispatchEvent(new Event("change"));
          },
        );
        recognitionSuggestionGroup.hidden = false;

        if (isUncertain) {
          recognitionSuggestions.value = "";
          foodNameInput.value = "";
          if (data.estimate?.status === "estimated") {
            gramsInput.value = data.estimate.grams;
            renderEstimateBox(estimatedPreview, data.estimate);
          } else if (data.estimate) {
            renderEstimateBox(estimatedPreview, data.estimate);
          }
          requireConfirmation();
          const message = data.recognition?.message ||
            "Low confidence suggestions.";
          showStatus(
            `${message} Suggestions are shown marked as low confidence; verify or enter the food name manually.`,
          );
        } else {
          recognitionSuggestions.value = suggestions[0].name;
          foodNameInput.value = suggestions[0].name;
          if (data.estimate?.status === "estimated") {
            gramsInput.value = data.estimate.grams;
            renderEstimateBox(estimatedPreview, data.estimate);
          } else if (data.estimate) {
            renderEstimateBox(estimatedPreview, data.estimate);
          }
          requireConfirmation();
          showStatus(
            `Model suggestion: ${suggestions[0].name}. Estimated reference portion and nutrition are shown below; edit grams if needed and confirm.`,
          );
        }
      } else {
        clearRecognitionSuggestions();
        foodNameInput.value = "";
        requireConfirmation();
        const message = data.recognition?.message ||
          "The model did not return a usable food suggestion.";
        showStatus(`${message} You can enter the food name manually.`);
      }
    } catch (_error) {
      loadingState.hidden = true;
      analysisContent.hidden = false;
      analyzeImageButton.disabled = false;
      showStatus("The image request failed. Please try again.", true);
    }
  });
}

if (foodNameInput && prepareImageButton) {
  const hideEstimatedPreview = () => {
    if (estimatedPreview) {
      estimatedPreview.hidden = true;
      estimatedPreview.textContent = "";
    }
    if (confirmedResult) {
      confirmedResult.hidden = true;
      confirmedResult.textContent = "";
    }
  };

  foodNameInput.addEventListener("input", () => {
    hideEstimatedPreview();
    requireConfirmation();
  });

  recognitionSuggestions.addEventListener("change", async () => {
    foodNameInput.value = recognitionSuggestions.value;
    hideEstimatedPreview();
    requireConfirmation();
    const grams = Number(gramsInput.value) || 100;
    fetchEstimatePreview(foodNameInput.value, grams, estimatedPreview);
  });

  gramsInput.addEventListener("input", () => {
    hideEstimatedPreview();
    requireConfirmation();
    const grams = Number(gramsInput.value);
    if (foodNameInput.value.trim() && Number.isFinite(grams) && grams >= 1 && grams <= 5000) {
      fetchEstimatePreview(foodNameInput.value, grams, estimatedPreview);
    }
  });
  gramsMinusBtn?.addEventListener("click", () => adjustGramsInput(gramsInput, -25));
  gramsPlusBtn?.addEventListener("click", () => adjustGramsInput(gramsInput, 25));
  confirmationCheck.addEventListener("change", updateCalculateButton);

  prepareImageButton.addEventListener("click", async () => {
    const grams = Number(gramsInput.value);

    if (!Number.isFinite(grams) || grams < 1 || grams > 5000) {
      showStatus("Enter a portion weight between 1 and 5000 grams.", true);
      return;
    }

    loadingState.hidden = false;
    analysisContent.hidden = true;

    try {
      const confirmationResponse = await fetch("/api/confirmation/prepare", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({
          food_name: foodNameInput.value,
          grams,
          confirmed: confirmationCheck.checked,
        }),
      });
      const confirmation = await confirmationResponse.json();

      if (!confirmationResponse.ok) {
        loadingState.hidden = true;
        analysisContent.hidden = false;
        showStatus(confirmation.error || "Confirmation is incomplete.", true);
        return;
      }

      const nutritionResponse = await fetch("/api/nutrition/calculate", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({
          food_name: confirmation.food.name,
          grams: confirmation.portion.grams,
        }),
      });
      const data = await nutritionResponse.json();

      loadingState.hidden = true;
      analysisContent.hidden = false;

      if (!nutritionResponse.ok) {
        showStatus(data.error || "Nutrition could not be calculated.", true);
        return;
      }

      const preparationNote = data.food.state === "raw"
        ? "Reference is for raw food; cooking and added ingredients are not included."
        : "Preparation and recipe differences may affect the result.";
      const methodNote = data.food.method
        ? ` Method: ${data.food.method}.`
        : "";
      const resistantStarchNote = data.food.fibre_includes_resistant_starch
        ? " Raw potato fibre includes resistant starch; do not use for cooked dishes."
        : "";

      if (estimatedPreview) {
        estimatedPreview.hidden = true;
      }
      if (confirmedResult) {
        renderNutritionCard(confirmedResult, {
          title: `${fmtMacro(data.grams, "g")} ${data.food.name}`,
          badgeText: "User confirmed",
          isConfirmed: true,
          nutrients: data.nutrients,
          metaText: `${preparationNote}${resistantStarchNote}${methodNote} Source: ${data.source.name}, ${data.data_version}.`,
        });
      }

      showStatus(
        `Calculated nutrition for ${fmtMacro(data.grams, "g")} ${data.food.name} (user confirmed).`,
      );
    } catch (_error) {
      loadingState.hidden = true;
      analysisContent.hidden = false;
      showStatus("Nutrition calculation failed. Please try again.", true);
    }
  });
}

if (calculateThaliButton) {
  calculateThaliButton.addEventListener("click", async () => {
    const itemsPayload = [];
    for (const state of thaliItemStates) {
      const grams = Number(state.gramsInput.value);
      if (!Number.isFinite(grams) || grams < 1 || grams > 5000) {
        showStatus(
          `Enter a portion weight between 1 and 5000 grams for Item #${state.regionId}.`,
          true,
        );
        return;
      }
      itemsPayload.push({
        region_id: state.regionId,
        food_name: state.foodInput.value,
        grams,
        confirmed: state.confirmCheck.checked,
      });
    }

    calculateThaliButton.disabled = true;
    loadingState.hidden = false;
    clearStatus();

    try {
      const response = await fetch("/api/thali/calculate", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({items: itemsPayload}),
      });
      const data = await response.json();

      loadingState.hidden = true;
      updateThaliCalculateButton();

      if (!response.ok) {
        showStatus(data.error || "Thali nutrition could not be calculated.", true);
        return;
      }

      const byRegion = new Map(
        (data.items || []).map((entry) => [entry.region_id, entry]),
      );
      thaliItemStates.forEach((state) => {
        const entry = byRegion.get(state.regionId);
        if (!entry) return;
        if (entry.status === "calculated") {
          const resistantNote = entry.food.fibre_includes_resistant_starch
            ? " Raw potato fibre includes resistant starch."
            : "";
          renderNutritionCard(state.resultBox, {
            title: `${fmtMacro(entry.grams, "g")} ${entry.food.name}`,
            badgeText: "User confirmed",
            isConfirmed: true,
            nutrients: entry.nutrients,
            metaText: `Method: ${entry.food.method}.${resistantNote} Source: ${entry.source.name}.`,
          });
        } else {
          state.resultBox.hidden = false;
          state.resultBox.classList.add("is-unavailable");
          state.resultBox.textContent = entry.error || "Nutrition data is not available.";
        }
      });

      if (thaliTotals && data.totals) {
        const metaNote = data.partial
          ? `${data.unavailable_count} item(s) lacked verified nutrition data and were excluded from totals. Hidden ingredients and recipe variations are unknown.`
          : "All values are deterministic estimates from user-confirmed weights. Hidden ingredients and recipe variations are unknown.";
        renderNutritionCard(thaliTotals, {
          title: `Thali total (${data.calculated_count} of ${thaliItemStates.length} items, ${fmtMacro(data.totals.grams, "g")})`,
          badgeText: "User confirmed",
          isConfirmed: true,
          nutrients: data.totals.nutrients,
          metaText: metaNote,
        });
      }

      showStatus("Calculated per-item nutrition and thali totals.");
    } catch (_error) {
      loadingState.hidden = true;
      updateThaliCalculateButton();
      showStatus("Thali nutrition calculation failed. Please try again.", true);
    }
  });
}

if (boxCanvas) {
  const getNormalizedPoint = (event) => {
    const rect = boxCanvas.getBoundingClientRect();
    const x = Math.min(1, Math.max(0, (event.clientX - rect.left) / rect.width));
    const y = Math.min(1, Math.max(0, (event.clientY - rect.top) / rect.height));
    return {x, y};
  };

  boxCanvas.addEventListener("pointerdown", (event) => {
    if (!selectedImageFile || drawnBoxes.length >= 20) {
      return;
    }
    event.preventDefault();
    event.stopPropagation();
    boxCanvas.setPointerCapture(event.pointerId);
    activeDragStart = getNormalizedPoint(event);
    activeDragCurrent = activeDragStart;
    renderBoxes();
  });

  boxCanvas.addEventListener("pointermove", (event) => {
    if (!activeDragStart) return;
    event.preventDefault();
    activeDragCurrent = getNormalizedPoint(event);
    renderBoxes();
  });

  const finishDrag = (event) => {
    if (!activeDragStart) return;
    const endPoint = getNormalizedPoint(event);
    const x = Math.min(activeDragStart.x, endPoint.x);
    const y = Math.min(activeDragStart.y, endPoint.y);
    const width = Math.abs(endPoint.x - activeDragStart.x);
    const height = Math.abs(endPoint.y - activeDragStart.y);

    activeDragStart = null;
    activeDragCurrent = null;

    if (width * boxCanvas.width >= 16 && height * boxCanvas.height >= 16) {
      drawnBoxes.push({
        x: Number(x.toFixed(6)),
        y: Number(y.toFixed(6)),
        width: Number(width.toFixed(6)),
        height: Number(height.toFixed(6)),
      });
      updateBoxToolbar();
    }
    renderBoxes();
  };

  boxCanvas.addEventListener("pointerup", finishDrag);
  boxCanvas.addEventListener("pointercancel", () => {
    activeDragStart = null;
    activeDragCurrent = null;
    renderBoxes();
  });

  imagePreview?.addEventListener("load", () => renderBoxes());
  window.addEventListener("resize", () => renderBoxes());
}

if (undoBoxButton) {
  undoBoxButton.addEventListener("click", () => {
    drawnBoxes.pop();
    updateBoxToolbar();
    renderBoxes();
  });
}

if (clearBoxesButton) {
  clearBoxesButton.addEventListener("click", () => {
    drawnBoxes = [];
    updateBoxToolbar();
    renderBoxes();
  });
}

if (uploadArea) {
  uploadArea.addEventListener("click", () => {
    if (!selectedImageFile) {
      imageInput?.click();
    }
  });
  uploadArea.addEventListener("keydown", (event) => {
    if ((event.key === "Enter" || event.key === " ") && !selectedImageFile) {
      event.preventDefault();
      imageInput?.click();
    }
  });
  uploadArea.setAttribute("role", "button");
  uploadArea.setAttribute("tabindex", "0");

  ["dragenter", "dragover"].forEach((eventName) => {
    uploadArea.addEventListener(eventName, (event) => {
      event.preventDefault();
      uploadArea.classList.add("is-dragover");
    });
  });

  ["dragleave", "drop"].forEach((eventName) => {
    uploadArea.addEventListener(eventName, () => {
      uploadArea.classList.remove("is-dragover");
    });
  });

  uploadArea.addEventListener("drop", (event) => {
    const [file] = event.dataTransfer.files;
    if (file) {
      showSelectedImage(file);
    }
  });
}
