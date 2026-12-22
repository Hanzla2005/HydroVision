# Acquisition files and quality control

The [quality log](quality_log.csv) records site, sensor, date, acquisition ID, status and percentage of the full square with valid pixels. For the six failed downloads the error column retains the HTTP status only. Coverage is a percentage from 0 to 100. The experiment tables use fractions from 0 to 1.

Each accepted observation has three PNGs and a JSON record under the site, sensor and year directory.

| Local folder | Use |
|---|---|
| Colorful Image | Rendered radar or RGB view for feature extraction |
| Processed Image | Visible water mask limited to valid pixels in the buffered HydroLAKES region |
| Valid Mask | Usable pixels for square and reservoir-region coverage |
| Metadata | Acquisition and processing information |

S1 uses descending IW VV, with water identified below -15 dB. S2 filters scenes below 80% cloud cover, requires Cloud Score+ cs_cdf of at least 0.55 and marks water where B3 exceeds B11. Terrain shadows, clouds and mixed shoreline pixels can affect these estimates. A missing pixel does not imply dry land.

The area calculation multiplies water pixel count by 0.0009 square kilometres on the exported grid. The experiment uses the masks, coverage and image features. [Download instructions](../scripts/README.md).
