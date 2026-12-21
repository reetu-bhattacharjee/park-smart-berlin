# Park Smart: a bike theft risk check for Berlin

How risky is it to leave my bike in this part of Berlin, at this time of day, for a bike of this price, compared with Berlin
on average? Park Smart answers this for every Berlin address, using open data from the police, the statistics office and the
transport association.

![Demo: typing an address and getting the risk score](docs/demo.gif)

*The app on my computer: Rathausstraße 1, at night, for a bike of €1,000–1,999. The maps show my own scores. Sources and
licences of the data in all pictures: see [Data credits](#data-credits).*

**Seeing it live:** the app is not hosted online. You can [start it yourself](#run-it-yourself) with two commands, or I can
show it to you in a call.

## What the app answers
You pick an address or an area, day (06–18) or night (18–06) and a price class. You get:
- a score (1.0 = Berlin average per resident) and the rank among Berlin's district regions,
- the likely number of such reported thefts in a typical month,
- the nearest region with a lower score,
- links to official advice on locking a bike.

The full answer for Rathausstraße 1, at night, for a bike of €1,000–1,999:

![Full answer page: score 2.7 x Berlin, rank, likely number of thefts and two maps](docs/app_answer.png)

## What the data shows
The rate of reported street thefts differs a lot between regions. In 2025, twelve regions had more than twice the Berlin rate,
and most of them are in or near the city centre.

![Map of street thefts per 1,000 residents in 2025, by region](docs/theft_rate_map.png)

## Which model, and how good is it?
To choose a model, all of them learned on 2025 and were compared on Jan–Apr 2026. For the final test, the best ones learned
again on 2025 to Apr 2026 and guessed May–Oct 2026, months that no choice had used. The error is the mean Poisson deviance, a measure made for counts; lower is better.

| Model | Choosing (Jan–Apr 2026) | Final test (May–Oct 2026) | Final test: average miss per region and month |
|---|---|---|---|
| Baseline (last year's thefts, shared out) | 0.860 | 0.955 | 4.0 thefts |
| Poisson regression (region + season) | 0.759 | **0.912** | **3.8 thefts** |
| LightGBM (**chosen before the test**, used in the app) | **0.753** | 0.917 | 4.2 thefts |

What I read from this:
- Both models beat the baseline on the final test, by about 4–5 % in deviance. The gain is small.
- The simpler Poisson model did slightly better than LightGBM on the final test, and LightGBM's average miss is a little
  larger than the baseline's. I kept LightGBM because I had fixed the rule before the test. Changing the model
  after seeing the result would make the final test worthless as a check.
- For a next version I would choose the Poisson model: about the same accuracy, and much easier to explain.

## Decisions that shaped the result
- **Thefts per resident, not theft counts.** Regions with more people have more thefts, so counts alone would mislead.
- **Time windows are shared out.** A police report gives a time window, not one moment. A window from 16:00 to 20:00 counts
  partly as day and partly as night, by its hours.
- **Test on later months only.** The model is judged on months after the ones it learned from, as in real use.
- **The app only looks up finished scores.** It runs no model, needs no internet service and does not save what you type.

## What the score cannot say
- It is not the chance that your bike is stolen: the data do not say how many bikes are parked anywhere.
- It is a score for a whole region, not for a street.
- It covers reported street thefts only. Unreported thefts and thefts from cellars are missing.

## Run it yourself
The app (Python 3.12; the data it needs is included):
```
pip install -r app/requirements.txt
streamlit run app/streamlit_app.py
```
Run both commands inside the downloaded repository folder (`git clone`, or **Code → Download ZIP** on GitHub).

The notebook: `pip install -r requirements.txt`, put the police file and the VBB timetable in `Data/` as described at the top
of the notebook, then run it from top to bottom. The map layers download themselves.

## What is in this repository
| Path | Content |
|---|---|
| `park_smart_berlin_bike_theft.ipynb` | the whole analysis: download and clean the data, findings, training table, models, final test, score table; saved with its charts, without the printed tables |
| `app/streamlit_app.py` | the app |
| `app/data/` | the three files the app reads, built by the notebook |
| `docs/` | the pictures on this page |
| `requirements.txt`, `app/requirements.txt` | packages for the notebook and for the app |

## Data credits
- Bike thefts: Polizei Berlin, "Fahrraddiebstahl in Berlin", [CC BY](https://opendefinition.org/licenses/cc-by/),
  https://daten.berlin.de/datensaetze/fahrraddiebstahl-in-berlin; version of 2 Nov 2026; cleaned and aggregated.
- Regions and residents: Amt für Statistik Berlin-Brandenburg / [Lebensweltlich orientierte Räume (LOR) (01.01.2021)](https://daten.berlin.de/datensaetze/lebensweltlich-orientierte-raume-lor-01-01-2021-wfs-34c86848) and
  Amt für Statistik Berlin-Brandenburg / [Einwohnerdichte 2024 (Umweltatlas)](https://daten.berlin.de/datensaetze/einwohnerdichte-2024-umweltatlas-wfs-c085adc5),
  [CC BY 3.0 DE](https://creativecommons.org/licenses/by/3.0/de/); aggregated per region.
- Stations and stops: VBB Verkehrsverbund Berlin-Brandenburg GmbH, ["VBB-Fahrplandaten via GTFS"](https://daten.berlin.de/datensaetze/vbb-fahrplandaten-via-gtfs),
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/); stations and stop points counted per region.
- Bike stands: GB infraVelo GmbH, ["Fahrradabstellanlagen (seit 2021)"](https://daten.berlin.de/datensaetze/fahrradabstellanlagen-seit-2021-wfs-4f226c23), [dl-de/zero-2.0](https://www.govdata.de/dl-de/zero-2-0).
- Addresses: Amt für Statistik Berlin-Brandenburg, ["Adressen Berlin"](https://daten.berlin.de/datensaetze/adressen-berlin-wfs-634ab8ba), [dl-de/zero-2.0](https://www.govdata.de/dl-de/zero-2-0).

This project is not an official service of Polizei Berlin. Built during the WBS Coding School Data Science bootcamp.

## Licence
Code and notebook: [MIT licence](LICENSE), © 2026 Reetu Bhattacharjee. The data in `app/data/` and the pictures in `docs/`
are built from the sources above and are not covered by the MIT licence; the licences of those sources apply.
