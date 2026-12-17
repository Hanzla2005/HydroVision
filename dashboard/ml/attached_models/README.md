# Attaching Trained HydroVision Checkpoints

Drop your trained experiment checkpoints into the matching subfolder (or upload them from the **Model Lab** page in the web UI):

```
ml/attached_models/
  exp1_reservoir/   # LightGBM/XGBoost (.joblib), Ridge (.npz), ONNX (.onnx), LSTM/N-BEATS (.pt)
  exp2_weather/     # ONNX (.onnx), Keras/TF (.keras / .h5), or .joblib
  exp3_satellite/   # E1 Ridge/RF/XGBoost (.joblib), ONNX (.onnx), or PyTorch MLP/DualCNN/FusionCNN (.pt)
```

## Optional Metadata Sidecar (`<filename>.meta.json`)

When dropping a file directly into disk, you can add `<filename>.meta.json` alongside it:

```json
{
  "model_name": "LightGBM C1 Downstream",
  "station_id": "all",
  "configuration": "C1",
  "parameter": "downstream_discharge",
  "notes": "Phase 2 validation winner (max_depth=5, num_leaves=31)"
}
```

## Vercel vs. Local Runtime Guidance

- **Works directly on Vercel Fluid Compute (fast, lightweight):** `.npz` (NumPy), `.joblib` (scikit-learn / LightGBM / XGBoost when added to `requirements.txt`), and `.onnx` (`onnxruntime`).
- **Works locally (or on a dedicated ML backend if models are large):** `.pt` (PyTorch) and `.keras` / `.h5` (TensorFlow). Exporting PyTorch/Keras models to **ONNX** (`torch.onnx.export` or `tf2onnx`) lets them run cleanly in production without shipping 1+ GB deep-learning frameworks.
