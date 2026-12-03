# FMUCD dataset assessment

Source: [FMUCD, Mendeley Data, version 1](https://data.mendeley.com/datasets/cb8d2nsjss/1), CC BY 4.0. Inspected the user-supplied ZIP by streaming its CSV; no extraction or training import was performed.

| Check | Result |
| --- | ---: |
| Compressed ZIP | 182,920,212 bytes |
| Uncompressed CSV | 1,439,574,384 bytes |
| CSV columns | 38 |
| CSV rows | 3,731,442 |
| Distinct `(UniversityID, WOID)` values | 2,734,534 |
| Repeated rows by that key | 996,908 |
| Planned maintenance rows (`PPM`) | 2,224,663 |
| Unplanned maintenance rows (`UPM`) | 1,469,204 |
| Missing priority values | 949,209 |
| Missing work-order descriptions | 1,061 |

Useful columns include `WODescription` (text), `SystemDescription` (rough category), `WOPriority` (source priority), `PPM/UPM`, `UniversityID`, and `WOID`.

Priority codes vary by university: some use numeric values, while others spell out emergency, urgent, expedited, routine, planned, or preventive maintenance. Applying one numeric mapping to the entire CSV would produce incorrect labels. Even the explicit labels use different response windows from CampusOps; for example, one university calls a one-day response an emergency.

A conservative first filter retaining only unplanned work orders with nonempty descriptions and explicit priority labels yields **100,836 distinct work orders** from universities 2, 3, 7, and 9. This is a candidate pool for mapping and review, not a ready training set. Some descriptions are generic templates repeated thousands of times. `SystemDescription` combines lighting with electrical and includes many systems outside CampusOps's six categories.

Recommendation: use selected unplanned work orders for **category pretraining or external evaluation** after mapping systems and deduplicating descriptions. For priority, have staff review a stratified sample against CampusOps's Critical/Urgent/Normal policy before using it to train or report accuracy. Keep all work orders from the same university and related work-order family together when evaluating transfer to campus reports. Hold out real CampusOps complaints for the final test.

## External inference probe

After training the advisory model only on the bundled 116 synthetic/curated examples, a deterministic reservoir sample of 250 distinct, unplanned FMUCD work orders with explicit source priority labels and descriptions of at least 25 characters was passed through the model. Predictions are saved to `data/fmucd_250_inference.csv`. The model marked all 250 for staff review; 219 priority suggestions were the low-confidence Normal fallback, 15 were Urgent, and 16 were Critical. These are inference counts, **not accuracy**: FMUCD priority labels have not been mapped or reviewed against CampusOps policy. No FMUCD row was used for training.
