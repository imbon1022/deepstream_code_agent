# Project Guidelines

## Code Style
- This repository is an AI-assisted DeepStream SDK development toolkit for generating video analytics pipelines.
- Code should be generated using the Python `pyservicemaker` API, not C/C++ bindings.
- For metadata iteration, always use `.frame_items()` and `.object_items()` (iterators, not lists). Never use `len()` on them.
- Ensure `obj_meta.label` is used instead of the C API name `obj_meta.obj_label`.

## Architecture
- Target Platform: DeepStream SDK 9.0 (GStreamer 1.24.2, CUDA 13.1, TensorRT 10.14.1.48) on Ubuntu 24.04.
- Typical pipeline architecture consists of: Source → StreamMux → Inference → [Tracker] → OSD → Renderer.
- **NVMM (GPU Memory)**: Always use NVMM for buffers for zero-copy transfers. Use `memory:NVMM` in caps strings.
- **Default Source**: Use `nvurisrcbin` as the default source as it automatically handles RTSP, HTTP, and local `file://` URIs.
- Consult reference material in `skills/deepstream-dev/references/`. Centralized knowledge prevents hallucinations.

## Build and Test
- There is no traditional build/test suite. 
- Ensure virtual environments for running Python scripts include `pyservicemaker`:
  `pip install /opt/nvidia/deepstream/deepstream/service-maker/python/pyservicemaker*.whl pyyaml`
- Typical usage involves activating the skill in an AI assistant and using example prompts from the `example_prompts/` directory to generate runnable apps. 

## Conventions
- **Minimal Pipeline First**: Only add components explicitly requested (e.g., no unnecessary tracker, analytics, or Kafka).
- **Request Pad Templates**: Use `"sink_%u"` instead of literal pad names like `"sink_0"`.
- **Buffer Cloning**: Always use `buffer.extract(0).clone()` for async processing.
- **Thread/Process Models**: Queue types must match the model (`queue.Queue` for threads, `multiprocessing.Queue` for processes).
- **Asynchronous Sinks**: Sinks with tee splits or dynamic sources MUST have `async=0` to avoid deadlocks in the PAUSED state.
- **nvinfer Config Format**: 
  - YAML: `property:` section with space (`key: value`).
  - INI: `[property]` section with equals sign (`key=value`).
- **Dynamic ONNX Models**: Must include `infer-dims` (e.g., `infer-dims=3;640;640`).
- **YOLO Format**: Match `cluster-mode` (e.g., v8/v11 use `cluster-mode: 2`, v10/v26+ use `cluster-mode: 4`).
- **Probes**: Do not attach probes directly to a sink element (can cause `Probe failure`); attach to `nvinfer` or `nvosdbin` instead.