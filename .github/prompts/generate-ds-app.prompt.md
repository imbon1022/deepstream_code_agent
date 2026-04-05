---
description: "Generate a DeepStream application boilerplate based on example templates"
---

# Task
Generate a complete Python script using the DeepStream `pyservicemaker` API to construct a video analytics pipeline exactly matching the user's requested components (e.g., RTSP, YOLOv8, DeepSORT Tracker).

# Instructions
1. First, consult the reference guides in `skills/deepstream-dev/references/`.
2. Review the closest matching template in the `example_prompts/` directory to understand the structural pattern.
3. Build the pipeline following standard DeepStream architecture: Source → StreamMux → Inference → [Tracker] → OSD → Renderer.
4. **Critical Checks**:
   - Ensure `async=0` is used on sink elements if dynamic sources or `tee` elements are involved.
   - Use `memory:NVMM` where appropriate.
   - For YOLO models, ensure the correct `cluster-mode` is set depending on the YOLO version.
5. Provide the final Python code and brief setup/run instructions.