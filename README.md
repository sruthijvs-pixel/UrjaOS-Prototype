# UrjaOS - Streamlit Prototype

## Contents

- app.py: Streamlit application
- requirements.txt: required Python packages
- data/processed/: validated HIPE reference dataset

## Run locally

1. Extract the ZIP file.
2. Open a terminal in the project folder.
3. Install dependencies:

   pip install -r requirements.txt

4. Launch the application:

   streamlit run app.py

## Application sections

1. Plant Control Tower
2. Machine Diagnostics
3. Data Quality & Scope

## Data scope

The included HIPE data is measured reference data from a
German power-electronics factory. It is not actual data
from an Indian forging factory.

The simulated forging-factory dataset will be added
as a separate data context in a later prototype phase.

## Important calculations

- Plant electricity: MainTerminal meter only
- Interval energy: average kW x 0.25 hours
- PickAndPlaceUnit: exact -0.01 kW offset adjusted only
  in the analytical copy
- Other negative readings retained
- Missing records remain null
