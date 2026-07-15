# OCR Subsystem Design
## Study Matrix — AI Doubt Solving Assistant

Version: 1.2.0 · Status: Milestone 4 — OCR Processing Engine implemented

---

## 0a. Milestone 4 Implementation Status

`app.modules.ocr` implements this document's pipeline (§2), preprocessing (§3), confidence scoring (§5), fallback strategy (§9), and error handling (§11) — with the following implementation-time scope decisions, each a deliberate, documented simplification rather than a silent substitution:

- **No separately-trained content classifier (§4).** Region typing is a deterministic heuristic (`app.modules.ocr.infrastructure.region_classification`: symbol-density → equation, short/no-terminal-punctuation → heading, else paragraph) applied to whatever text blocks the OCR engine itself returns — not a lightweight CV model run *before* OCR as originally envisioned. Table/diagram structure extraction is not implemented. This is a v1 substitute; a trained classifier remains the documented future upgrade.
- **Engine fallback is whole-page, not per-region (§9).** PaddleOCR/EasyOCR/Tesseract each process a full page image in one call and return their own natively-detected text blocks — there is no separate region-level retry, since the engines aren't invoked per-region in this implementation. If a page's mean confidence falls below `Settings.ocr_low_confidence_threshold`, the *whole page* is re-run against the next engine, and the job is marked `degraded` (not `failed`) if every engine is exhausted below threshold.
- **No Model Registry integration (§14) yet.** Engine selection is `Settings`-driven (`OCR_PADDLEOCR_ENABLED`/`OCR_EASYOCR_ENABLED`, both default `false`; Tesseract has no such flag — it's always in the chain) rather than resolved from `AI_PLATFORM.md`'s Model Registry. This was outside Milestone 4's explicit scope; wiring engine selection through the registry is a documented future enhancement, not a regression.
- **PaddleOCR/EasyOCR are optional dependencies** (`pyproject.toml`'s `ocr-engines` Poetry group — `paddlepaddle`/`torch`, multi-GB, not installed by default), imported lazily inside each adapter so their absence never breaks the application; only `tesseract-ocr` (via `pytesseract`, plus the system binary — see `Dockerfile`) is expected to always be present, matching this document's own §13 framing of Tesseract as the availability-guarantee tier.
- **Malware scanning is a real, honest stub** (`NoOpVirusScanAdapter`) — the hook and every call site are real; the actual scanning engine (ClamAV or equivalent, `SECURITY.md` §6) remains a deferred infrastructure choice, the same pattern already established for `LoggingEmailSender` (Milestone 2).
- **Background processing** uses Starlette `BackgroundTasks` (in-process), not the platform-wide job queue `docs/ROADMAP.md` Milestone 5 will introduce — retry is bounded (`Settings.ocr_max_retries`, default 3) and automatic (an immediate re-attempt on a retryable failure, no delay/backoff scheduler yet); the terminal `failed`/`degraded` status *is* this milestone's Dead Letter Queue — there's no separate queue-level DLQ.

## 0. Changelog (v1.0.0 → v1.1.0)

| Fix | Change |
|-----|--------|
| Classifier failure mode undefined | §4 now defines a fallback when the content-region classifier itself has low confidence. |
| OCR-as-injection-vector left implicit | §11 now explicitly cross-references SECURITY.md §5b rather than leaving the connection unstated. |
| Model registry ownership | §12 engines are now registered entries per `AI_PLATFORM.md` §1, not a hardcoded list. |

## 1. Scope

Extract machine-readable content from student-submitted images covering: printed text, handwritten notes, mathematical equations, tables, scientific diagrams, charts, and flowcharts — feeding structured output into the Question Orchestration and RAG pipelines (see ARCHITECTURE.md §9-10).

## 2. Pipeline Overview

```mermaid
flowchart LR
    UP[Upload] --> VAL[Validate: type/size/malware scan]
    VAL --> PRE[Preprocess]
    PRE --> ROUTE[Engine Router]
    ROUTE --> ENG1[PaddleOCR - printed/handwriting]
    ROUTE --> ENG2[Math Detector - equations]
    ROUTE --> ENG3[Table Detector - tables]
    ENG1 --> MERGE[Result Merge + Layout Reconstruction]
    ENG2 --> MERGE
    ENG3 --> MERGE
    MERGE --> CONF[Confidence Scoring]
    CONF --> OUT[Structured Output]
    CONF -->|low confidence| FALLBACK[Fallback Engine / User Confirmation]
    FALLBACK --> MERGE
```

## 3. Image Preprocessing

| Step | Technique | Purpose |
|------|-----------|---------|
| Deskew | Hough transform / projection profile angle detection | Correct rotated photo captures |
| Noise Removal | Adaptive thresholding, median/bilateral filtering | Improve OCR accuracy on phone-camera noise |
| Enhancement | Contrast normalization (CLAHE), binarization | Improve legibility of low-light or faint handwriting |
| Cropping | Document/page boundary detection | Remove background clutter |

## 4. Engine Routing

- **Content classifier** (lightweight CV model) first tags regions of the image: `printed_text`, `handwriting`, `equation`, `table`, `diagram/chart`. If the classifier's own confidence for a region falls below threshold (e.g., 0.6), the region is **not** forced into a single guessed category — it is instead run through both the primary text engine and the equation recognizer in parallel, and the result with the higher downstream OCR confidence (§5) is kept. This avoids a low-confidence misclassification (e.g., a table mistaken for printed text) silently producing a low-quality single-engine attempt with no recovery path.
- Each region is routed to the engine best suited for it rather than running one monolithic OCR pass:
  - Printed/handwritten text → primary OCR engine (PaddleOCR).
  - Mathematical notation → specialized equation recognition (e.g., a LaTeX-OCR style model) producing LaTeX/MathML.
  - Tables → table-structure recognition producing row/column-aware output, not flattened text.
  - Diagrams/flowcharts → structure extraction (node/edge detection) rather than character OCR, feeding a structured description into the Diagram/RAG context rather than free text.

## 5. Confidence Scoring & Bounding Boxes

- Every recognized text span carries a per-token and per-region confidence score (0.0–1.0) and a bounding box `[x0, y0, x1, y1]` in normalized image coordinates.
- Region-level confidence is the length-weighted mean of token confidences; the overall job confidence is the minimum of region confidences that fall within the "core answerable content" (excludes background noise regions).

## 6. Equation Detection

- Equation regions are detected by the content classifier (§4) and passed to a math-aware recognizer producing LaTeX; the LaTeX is validated by attempting a parse (reject/flag malformed output for fallback) before being merged into the structured output.

## 7. Language Detection

- A fast language-ID pass on printed-text regions selects the OCR language model/dictionary (initially English + one regional language per SRS.md assumptions); mixed-language documents are handled per-region rather than assuming a single document-wide language.

## 8. Output Schema

```json
{
  "job_id": "uuid",
  "status": "completed",
  "overall_confidence": 0.93,
  "language": "en",
  "regions": [
    {
      "type": "printed_text | handwriting | equation | table | diagram",
      "text": "string (or LaTeX for equation, structured JSON for table/diagram)",
      "bounding_box": [0.02, 0.10, 0.55, 0.18],
      "confidence": 0.95
    }
  ],
  "engine_used": ["paddleocr", "math-ocr"],
  "warnings": ["low_confidence_region: table@2"]
}
```

## 9. Fallback Strategy

1. If a region's confidence falls below the configured threshold (e.g., 0.75), retry that region with the secondary engine (EasyOCR).
2. If still below threshold, fall back to Tesseract (offline, no external dependency) to guarantee availability even if a self-hosted ML engine is degraded.
3. If confidence remains low after all engine fallbacks, the region is flagged (`warnings`) and, per FR-2/Risk Analysis in SRS.md, the client is prompted to confirm or manually correct the extracted text before it is sent downstream — preventing a misread question from silently producing a wrong answer.
4. Optional cloud OCR (e.g., a managed vision API) is configurable as a last-resort tier for enterprise deployments that accept the external dependency in exchange for higher accuracy; disabled by default to preserve the "no hard dependency on a cloud OCR vendor" constraint (SRS.md §7).

## 10. Performance Optimization

- Region-level parallelism: independent regions of the same image are processed concurrently across the worker pool rather than sequentially.
- GPU-backed inference for PaddleOCR/math recognition in a dedicated node pool, scaled independently from CPU-only API pods (see ARCHITECTURE.md §17).
- Result caching keyed on image content hash — a re-submitted identical image (common with retries) short-circuits to the cached result instead of re-running inference.

## 11. Error Handling

| Failure | Handling |
|---------|----------|
| Unsupported/corrupt file | `400`/`422` at upload validation, before entering the pipeline (API_SPEC.md §3) |
| Engine timeout | Circuit breaker trips after N consecutive timeouts; routes to fallback engine; job marked `degraded` if all engines exhausted |
| Partial region failure | Completed regions are still returned; failed regions are flagged in `warnings` rather than failing the whole job |
| Malware-flagged upload | Rejected before reaching any OCR engine (SECURITY.md §6), audit-logged |

**OCR output as a security surface**: extracted text (`regions[].text`) is untrusted content by construction — a crafted image can produce OCR output engineered to read as a system instruction once it reaches the LLM prompt. This is not a separate concern from prompt injection; it is handled by the exact same defenses applied to free-typed user text (SECURITY.md §5, §5b), applied uniformly to every OCR region's text before it enters any prompt.

## 12. Technology Comparison

| Engine | Strengths | Weaknesses | Role |
|--------|-----------|------------|------|
| PaddleOCR | Strong accuracy on printed + reasonable handwriting, supports layout analysis, self-hostable, GPU-accelerated | Heavier deployment footprint, model management overhead | **Primary engine** for printed text and handwriting |
| EasyOCR | Simple deployment, decent multi-language support, self-hostable | Lower accuracy on dense handwriting vs. PaddleOCR | **Secondary/fallback** engine |
| Tesseract | Lightweight, fully offline, no GPU requirement, zero external dependency | Weakest on handwriting and complex layouts | **Offline fallback / availability guarantee tier** |
| Cloud OCR (managed vision API) | Highest raw accuracy, minimal ops burden, frequently updated | Cost per call, external dependency, data residency/privacy considerations | **Optional last-resort tier**, opt-in per deployment |

## 13. Recommendation

Default to a self-hosted PaddleOCR-primary, EasyOCR-secondary, Tesseract-availability-floor stack. This satisfies the system constraint of not depending on a cloud OCR vendor for core functionality (SRS.md §7) while keeping a clear, config-driven escape hatch to cloud OCR for institutional customers who prioritize peak accuracy over self-hosting.

## 14. Industrial Deployment Strategy

- OCR engines run as a dedicated, independently-scaled service/module (`Ingestion & OCR`, ARCHITECTURE.md §3) on GPU-enabled node pools, fronted by the async job queue so spikes in image submissions queue rather than blocking the request path.
- Every OCR engine (and the content classifier) is a registered entry in the **Model Registry** (`AI_PLATFORM.md` §1), not a hardcoded engine list — version pinning and canary rollout (a new engine version compared against the incumbent on confidence/accuracy metrics before full rollout) follow the registry's `shadow → canary → active` promotion flow, gated by the same Evaluation Framework golden dataset used for the SRS.md §9 OCR accuracy targets (`AI_PLATFORM.md` §3).
- All engine adapters implement a common `OCRClientPort` interface (ARCHITECTURE.md §5), so adding, replacing, or A/B testing an engine is a new adapter, not a change to orchestration logic.
