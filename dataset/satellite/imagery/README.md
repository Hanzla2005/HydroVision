# Satellite imagery
Images are generated locally using the extraction script. The included quality_log.csv records the original run: 1477 accepted, 87 low coverage, 2 errors. Each accepted sensor-month has Colorful Image, Processed Image, Valid Mask and Metadata folders under site/sensor/year. The PNG filename is site_YYYY-MM_sensor.png. The S1 colorful image is actually grayscale replicated to RGB. See the main README for resolution and processing details. Raw imagery is not committed.

## Mask interpretation
The Valid Mask is a binary data-availability mask: white (255) means valid and black (0) means invalid. A fully white mask indicates complete coverage, not a failed segmentation. The Processed Image is a separate heuristic water mask (blue water, black non-water, gray invalid pixels). Neither mask is independently annotated ground truth.
