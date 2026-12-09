# UAE decisions and known gaps

The policy packs encode Federal Decree-Law No. 33 of 2021 and its Implementing
Regulation (Cabinet Resolution No. 1 of 2022), plus Oracle's UAE payroll
localization (*Implementing* and *Administering Payroll for the United Arab
Emirates*, 2025/26 editions). Where the law is silent or Oracle's behaviour
needs testing, the pack picks a worker-favourable, compliant default and lists
the point under `verify` so it appears in each plan's client to-do list.

This is implementation guidance, not legal advice. Each client's legal or
HR adviser should confirm interpretations.

## Interpretations (defaults chosen)

| Topic | Default | Why | Pack |
| --- | --- | --- | --- |
| Annual leave in the first year | 2.5 days/month from hire, usable after 6 months | Never less than Art 29's 2 days/month after 6 months, and simpler to run and explain. Switch with `accrual_basis=statutory_banding`. | annual-leave |
| Counting leave days | Working days, excluding public holidays | Worker-favourable. Art 29 doesn't say whether holidays inside leave count. | annual-leave |
| Carry-forward | Up to 30 days, never expiring | Statutory leave isn't forfeited automatically. | annual-leave |
| Leave payout at termination | Basic daily rate = basic x 12 / 365 | Art 29: payment in lieu is on the basic wage. | annual-leave |
| Sick leave year | Anniversary of hire | Art 31 counts 90 days "per year of service". | sick-leave |
| Overdue medical certificate | Notify, don't stop pay | Avoids automatic underpayment. HR decides. | sick-leave |
| Study leave pay | Paid | The law doesn't specify. Confirm with the client. | other-leaves |
| Hajj leave | Optional, once, 30 days, unpaid | Common practice. Not a stand-alone entitlement in the 2021 law. | other-leaves |
| Gratuity basis | Actual (365 days), basic salary only | Art 51. | gratuity |
| Setup effective date | 1951-01-01 | Fusion best practice, so converted history loads. | profile |

## Oracle behaviours to test during CRP/SIT

1. **Gratuity on resignation.** Oracle's guide still describes the old
   resignation fractions (none, one third, two thirds) for *unlimited*
   contracts. The 2021 law abolished unlimited contracts and resignation
   reductions. Record every contract as fixed term, and test a resignation at
   2 years' service: it should pay full gratuity. If it doesn't, raise an SR
   and use the End of Service Details override amount meanwhile.
2. **Gratuity cap.** Oracle's monthly accrual caps the total at "twice the
   monthly salary", but Art 51 caps it at 2 years' wage. Test a 20-year case.
3. **GPSSA rates under Decree-Law 57/2023.** Oracle switches GPSSA rates by
   registration date (31 October 2023). Test one Emirati hired before that date
   and one after.
4. **Public-holiday treatment** inside annual leave. Confirm with the client's
   legal adviser.

## Not in scope of the packs (handled elsewhere)

- Bank account numbers and WPS agent credentials: entered by the client in
  Fusion, never stored here.
- Ramadan reduced hours: a temporary schedule or time rule each year
  (Time and Labor).
- Nursing breaks (1 hour/day for 6 months): a working-time rule.
- Emiratisation (Nafis quota) reporting: covered by the delivered Nafis
  subsidy elements and reporting, not configured by these packs.
- Federal and emirate government entities: they follow their own HR laws.
  The packs target private-sector employers.
