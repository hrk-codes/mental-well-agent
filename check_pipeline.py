"""Check Pipeline frame routing."""
import inspect
from pipecat.pipeline.pipeline import Pipeline

src = inspect.getsource(Pipeline)
lines = src.split("\n")
for i, line in enumerate(lines):
    if "process_frame" in line or "push_frame" in line or "class Pipeline" in line:
        print(f"{i}: {line}")

# Also check FrameProcessor.push_frame
from pipecat.processors.frame_processor import FrameProcessor
src2 = inspect.getsource(FrameProcessor.push_frame)
print("\n=== push_frame ===")
print(src2[:1000])
