# ACMA data licence

- Source: the Australian Communications and Media Authority (ACMA), Register of Radiocommunications Licences (RRL), the data download `spectra_rrl.zip`: https://cdn.acma.gov.au/rrl/spectra_rrl.zip
- Download page: https://www.acma.gov.au/register-radiocommunication-licences-rrl (data download)
- Licence: the ACMA's "Licence to use the Register of Radiocommunications Licences", shipped in the zip as `LICENCE.TXT` and at https://cdn.acma.gov.au/offline-rrl/doc/LICENCE.TXT
- Attribution (the licence's own words, cl. 9, used wherever this data is credited):

  > Based on Australian Communications and Media Authority information

## The terms this source follows

- Cl. 5 grants a licence to "use, reproduce and adapt the Register, including the right to incorporate the Register in an electronic information retrieval system or in any other software product, to merge the Register with other material [...], to develop derivative material based on the Register, and to distribute any derivatives developed by you to third parties."
- Cl. 7: Client Information may not be used for "sending unsolicited commercial electronic messages in contravention of the Spam Act 2003", "making unsolicited telemarketing calls in contravention of the Do Not Call Register Act 2006" or "conducting unsolicited mail advertising."
  - Ferrite publishes no addresses or contact details, and the names are for labelling channels only. Don't use this data for marketing.
- Cl. 8: "Where the Licensee is a natural person, this Licence does not permit you to reproduce or distribute the Licensee's Client Information contained in the Register in any Derivative work authorised by this Licence."
  - No natural person's name is published. A name is kept only for government clients, companies and community groups with an ACN, and organizations without one whose name says so (the rule is in the README and `acma/build.py`'s `published_name`). Every other row is published as `name withheld`, with its position rounded to about 1 km.
- Cl. 9: "If you have modified or transformed the Register, or derived new material from the Register in any way, the following attribution must be used: 'Based on Australian Communications and Media Authority information'."
- Cl. 13: the ACMA does not endorse this use of the Register. This is not an official ACMA product.

## Changes

- Ferrite keeps granted Land Mobile transmitters in 136-174 and 400-470 MHz at a site with a position, shortens organizations' names to 16 characters, withholds the rest as above, rounds coordinates to 5 decimals and splits the rows into Maidenhead squares.
