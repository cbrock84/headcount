## Vendors that touch patient information

A vendor that creates, receives, stores or sends patient information on a provider's behalf is a
business associate. A signed business associate agreement has to be in place **before** any
information moves, including for a trial, a migration test or a support session.

The label on the contract does not decide this, and neither does whether the vendor looks at the data.
A cloud host storing encrypted records is a business associate. So is a billing company, a transcription
service, an answering service, or an AI tool that receives visit notes.

**What the agreement has to cover:** permitted uses, safeguards, reporting of breaches and unauthorized
uses, support for patient access and amendment, records available to federal regulators, the same terms
for subcontractors, return or destruction at the end, and the right to terminate. The Department of
Health and Human Services publishes sample provisions.

Negotiate these beyond the required terms:

- **Notice in days, not "without unreasonable delay."** The provider's own notification clock can start
  before the vendor finishes investigating.
- **Whether the vendor may de-identify and reuse the data**, including to train models. Silence tends to
  be read in the vendor's favor.
- **Who pays** for notification, credit monitoring and regulatory response.

**Screen the vendor for exclusion from federal programs**, along with its staff who work on federal
business. Payment does not reach items or services from an excluded party, and administrative services
count. `healthcare:provider-credentialing-and-enrollment` holds the screening routine.

Two purchases need another look before signature. A vendor that also sends or receives referrals goes to
`legal-risk:healthcare-fraud-and-abuse`. An existing agreement may need updating for the 2026 HIPAA
Privacy Rule changes, which give extra time to amend in certain circumstances.
