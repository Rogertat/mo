**Business-Goal Tiering of Interactions**

# Contents

[Contents 2](#_Toc235105906)

[1\. What this document covers 3](#_Toc235105907)

[2\. The tiering problem 3](#_Toc235105908)

[3\. The two approaches considered 3](#_Toc235105909)

[3.1 Approach A - Industry × Interaction 3](#_Toc235105910)

[3.2 Approach B - Goal × Interaction (chosen) 3](#_Toc235105911)

[3.3 How a tier is derived 4](#_Toc235105912)

[3.4 Why Approach B 4](#_Toc235105913)

[4\. The client-priority boost 4](#_Toc235105914)

[5\. The business goals (the tiering input) 4](#_Toc235105915)

[6\. One real example per industry 5](#_Toc235105916)

[6.1 BFSI 5](#_Toc235105917)

[6.2 E-commerce & Retail 5](#_Toc235105918)

[6.3 Travel & Hospitality 5](#_Toc235105919)

[6.4 SaaS 5](#_Toc235105920)

[6.5 Healthcare 6](#_Toc235105921)

[7\. Summary 6](#_Toc235105922)

# 1\. The Problem

Xerago TrueMeasure finds all the interactions on a website that are being tracked incorrectly, not tracked at all, or tracked but never used - surfacing them as **dark data**, **mistracked data**, and **unutilized data**.

However, not all of these interactions are equally relevant for the user to fix. When every finding is presented the same way, a problem emerges:

- Audit findings arrive as an undifferentiated list

**The Solution**

Tiering every interaction based on the business goal it serves, so the user has a clear eye on what to fix first:

- **T1 - Highly relevant** (business-critical)
- **T2 - Relevant**
- **T3 - Less relevant**

This turns a flat list of findings into a clear, prioritized view - the user acts on what matters most, instead of treating every interaction as equal.

# 2\. The approach considered

## 2.1 Approach - Business Goal × Interaction

Each interaction is first mapped to the business goal it serves, and the tier is then derived from two scores: how critical that goal is, and how directly the interaction sits on the goal's path.

This changes the question from "what industry is this?" to "what business outcome does this interaction drive, and how badly does it hurt if it breaks?" - a question that holds across every industry and company.

## 2.2 How a tier is derived

Each interaction is scored on two axes, 1 to 5:

| **Axis**                                                                  | **Score 5**                                         | **Score 3**                                              | **Score 1**                            |
| ------------------------------------------------------------------------- | --------------------------------------------------- | -------------------------------------------------------- | -------------------------------------- |
| **Goal Proximity - how directly the interaction sits on the goal's path** | It is the outcome (payment submit, consent capture) | One step before/after (add-to-cart, MFA trigger)         | Several steps removed (scroll, hover)  |
| **Consequence of Failure - how bad it is if this breaks**                 | Direct revenue or legal loss, often irreversible    | Funnel distortion; wrong decisions but no immediate loss | Cosmetic; no real business consequence |

**Tier rule: T1 = Proximity ≥4 AND Consequence ≥4 · T2 = either axis ≈ 3 · T3 = both ≤ 2 · N/A = interaction ot applicable to the business.**

The Consequence score comes directly from the criticality of the mapped goal (Section 5). Because of this, the same interaction lands in different tiers for different businesses automatically - MFA Completion scores Consequence 5 for a bank (compliance exposure) but 2 for a media site (no regulatory weight), so it is T1 for the bank and T3 for the media site, with no hand-maintained grid.

# 3\. The business goals (the tiering input)

Every interaction maps to one of eight goals. Each goal's criticality feeds the Consequence score, which is what pushes an interaction up or down the tiers.

| **Code** | **Goal**                         | **Criticality** | **What it is**                                                                          |
| -------- | -------------------------------- | --------------- | --------------------------------------------------------------------------------------- |
| **G1**   | Revenue Generation               | Critical        | Money is committed - checkout, booking, disbursement, plan upgrade.                     |
| **G2**   | Acquisition & Lead Conversion    | High            | Visitor becomes a lead/applicant/trial - sign-up, application, demo request.            |
| **G3**   | Trust, Risk & Compliance         | Critical        | Failure creates legal/regulatory/fraud exposure - KYC, OTP/MFA, consent, data-deletion. |
| **G4**   | Retention & Renewal              | High            | Keeping a customer alive - login return, renewal, re-engagement.                        |
| **G5**   | Service & Experience Resolution  | Medium          | Fixing/preventing a bad experience - support chat, errors, complaints, feedback.        |
| **G6**   | Engagement & Optimization Signal | Low             | Behavioural signals for UX/content decisions - scroll, hover, filter, tab.              |
| **G7**   | Brand Advocacy & Referral        | Low             | Users amplifying the brand - shares, ratings, comments, copy-link.                      |
| **G8**   | Product Adoption & Activation    | Medium          | User learning/adopting the product - feature use, content completion, onboarding.       |

_Rule of thumb: a Critical goal (G1, G3,) drives its interactions toward T1; a Low goal (G6, G7) keeps them at T3 unless they sit unusually close to a conversion._

# 4\. Real example per industry

The same mechanism produces different tiers depending on each industry's dominant goals. One interaction per goal shown below - these are the stories to tell on stage.

## 4.1 BFSI

**Dominant goals: G3 Compliance, G2 Acquisition, G1 Revenue**

| **Interaction**                   | **Goal**    | **Tier** | **Why it lands there**                                                                                            |
| --------------------------------- | ----------- | -------- | ----------------------------------------------------------------------------------------------------------------- |
| **OTP / MFA Completion**          | G3 Critical | T1       | Untracked OTP drop-off silently collapses card applications; the bank blames ad spend, not the verification step. |
| **Loan Application Step Advance** | G2 High     | T1       | Without step tracking, the bank can't see that the income-proof upload is where applicants quit.                  |
| **Payment / EMI Setup**           | G1 Critical | T1       | The money event; a duplicate fire inflates reported disbursals.                                                   |
| **Consent Withdrawn**             | G3 Critical | T1       | Legally material under DPDP 2025 / GDPR - a compliance gap, not just an analytics gap.                            |
| **FAQ Accordion Expand**          | G6 Low      | T2       | Policy-reading is a trust signal (boosted from usual T3), but not revenue-critical.                               |

## 4.2 E-commerce & Retail

**Dominant goals: G1 Revenue, G6 Merchandising**

| **Interaction**                | **Goal**    | **Tier** | **Why it lands there**                                                                            |
| ------------------------------ | ----------- | -------- | ------------------------------------------------------------------------------------------------- |
| **Order Confirmation**         | G1 Critical | T1       | THE revenue event; a double-fire on refresh inflates every ROI number downstream.                 |
| **Coupon Application Failure** | G1 Critical | T1       | Silent coupon failures look like random abandonment; untracked, the cause stays invisible.        |
| **Add to Cart**                | G1 Critical | T1       | If it fires before server confirmation, failed adds are counted as intent - inflating the funnel. |
| **Search with Zero Results**   | G6 → G5     | T1       | Direct evidence of a catalogue gap - lost demand you could stock.                                 |
| **Product Image Zoom**         | G6 Low      | T3       | Engagement signal only; losing it costs optimization insight.                                     |

## 4.3 Travel & Hospitality

**Dominant goals: G1 Revenue, G2 Search-to-book**

| **Interaction**                 | **Goal**    | **Tier** | **Why it lands there**                                                                          |
| ------------------------------- | ----------- | -------- | ----------------------------------------------------------------------------------------------- |
| **Booking Confirmation**        | G1 Critical | T1       | The revenue moment; mistracking corrupts channel attribution.                                   |
| **Date / Passenger Selection**  | G2 → G1     | T1       | If travellers can't complete selection and it's untracked, bookings drop with no visible cause. |
| **Search Filter Applied**       | G6 → G2     | T1       | Filtering is the core discovery path; usage reveals what travellers actually want.              |
| **Fare 'Hold' Click**           | G2 High     | T2       | High-intent hesitation signal, not yet a commitment.                                            |
| **Destination Blog Video Play** | G6 Low      | T3       | Inspiration content, far from the booking.                                                      |

## 4.4 SaaS

**Dominant goals: G1 Revenue, G8 Activation, G4 Renewal**

| **Interaction**               | **Goal**    | **Tier** | **Why it lands there**                                                        |
| ----------------------------- | ----------- | -------- | ----------------------------------------------------------------------------- |
| **Trial-to-Paid Checkout**    | G1 Critical | T1       | The conversion event that defines the business.                               |
| **Feature Used in Trial**     | G8 Medium   | T2       | Activation signal that predicts conversion; losing it blinds the growth team. |
| **Whitepaper / Doc Download** | G2 → G8     | T1       | A gated-content download is a high-value lead signal in SaaS.                 |
| **Keyboard Shortcut Used**    | G8 Medium   | T2       | Power-user adoption signal on dashboards/admin panels.                        |
| **Blog Scroll Depth**         | G6 Low      | T3       | Top-of-funnel content signal only.                                            |

## 4.5 Healthcare

**Dominant goals: G2 Appointment conversion, G3 Consent & privacy**

| **Interaction**                 | **Goal**    | **Tier** | **Why it lands there**                                                             |
| ------------------------------- | ----------- | -------- | ---------------------------------------------------------------------------------- |
| **Appointment Payment**         | G1 Critical | T1       | The transaction; mistracking breaks revenue and appointment reconciliation.        |
| **Patient Consent Submit**      | G3 Critical | T1       | Regulatory requirement; a missed consent capture is a compliance exposure.         |
| **Insurance Verification**      | G3 Critical | T1       | Failure blocks the whole appointment journey.                                      |
| **'Call to Book' (tel:) Click** | G2 → G5     | T1       | Phone booking dominates; an untracked tel: click makes most conversions invisible. |
| **Health-tip Article Read**     | G6 Low      | T3       | Engagement content, far from the appointment.                                      |

# 5\. Summary

The tiering layer takes each interaction from the taxonomy, maps it to the business goal it serves, scores the goal's criticality and the interaction's proximity to it, and derives a tier. The result is that a broken tag is instantly translated into business risk - and the same interaction is tiered correctly for a bank, a retailer, or a media site without a hand-built grid._._