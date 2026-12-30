# Airport data licence

- Source: OurAirports, https://ourairports.com/data/ (files from https://davidmegginson.github.io/ourairports-data/: `airports.csv`, `airport-frequencies.csv`).
- Licence: public domain. OurAirports' data page: "All data is released to the Public Domain".
- No attribution is required; we credit OurAirports anyway:

  > Airport data from OurAirports (ourairports.com), public domain.

- Changes: Ferrite keeps open airports' 108-137 MHz frequencies, names each airport by its ICAO code (else its GPS or local code), rounds coordinates to 5 decimals and splits the rows into 2-character Maidenhead fields.
- OurAirports' data comes with no guarantee of accuracy; never use it for navigation.

## US Center frequencies

- Source: Federal Aviation Administration, [28-day NASR subscription](https://www.faa.gov/air_traffic/flight_info/aeronav/aero_data/NASR_Subscription/), ARTCC Facilities (`AFF.zip`, `AFF.txt`). Each cycle includes the layout under `Layout_Data/aff_rf.txt`.
- Licence: US federal government data, public domain in the US ([17 USC 105](https://www.law.cornell.edu/uscode/text/17/105)). We credit the FAA and give the effective date in the airport index.
- Changes: Ferrite selects VHF Center assignments, converts site coordinates from arcseconds to degrees, shortens names, removes duplicate airport associations and tiles the result with the airport frequencies.
- For radio monitoring only. This is a filtered extract, not official flight information. Never use it for navigation.
