# Indian outbound voice provider investigation

**Verified public evidence on 30 November 2026.** Verification applies to the cited documents, not account approval or a binding quote. No vendor was contacted and no services were activated. See [pricing and evidence matrix](PROVIDER-PRICING-MATRIX.md) for number/rate/trial fields and [cost model](TOTAL-COST-MODEL.md) for normalized scenarios.

## Rankings for LeadFlow today

| Objective | Ranking and reasoning |
|---|---|
| A. Cheapest legitimate five-call entry | **UNKNOWN overall.** Vobiz is the lowest incremental engineering effort on the existing account if a carrier-authorised promotional route and actual tariff are available. Plivo Professional is the best published pay-as-you-go comparator. Its standard ₹0.38/min is not a firm 140 quote. Exotel publishes a ₹9,999 general business-phone package, but the relevant minimum for approved promotional SIP is quote-based. |
| B. Best SIM-like option | **Plivo Professional (INFERRED), Vobiz second.** Both are programmable and SIP-capable. Plivo has transparent general rates and official 140 onboarding. Vobiz has locally observed recharge and spend, as well as policy for the approved promo route. Neither has verified public consumer-SIM-like onboarding for an unregistered promotional caller. Check actual quote and upfront requirements before committing. |
| C. Best scaling path | **Plivo India 140 SIP, then Vobiz or Airtel IQ via quote (INFERRED).** Plivo’s documented 140 workflow, charging pulse and standard SIP support minimize route and billing ambiguity. Airtel IQ and Exotel are useful enterprise benchmarks where provisioning and a low-volume/volume-transition quote matter more than standard public tariff. Verify CPS, concurrency, CDR latency, contact preferences and routing by contract. No call-quality ranking was measured. |

## Carrier and platform notes

### Vobiz

**VERIFIED:** Own account shows one usable trial outbound trunk with Digest auth, prepaid wallet and existing LiveKit integration. Published India coverage separates local/landline service traffic from 140 promotional voice. Promotional requirements include Tata DLT PE information, signed letter, entity/GST documents and signatory KYC. A separate inbound number is needed for normal callback handling on an outbound-only 140 route. India pricing requires a quote. Vendor describes TCP/TLS capabilities across its product range and India media anchoring, but actual codec subset, TLS operation and throughput belong to the account. [Coverage](https://www.vobiz.ai/coverage/in/) · [SIP](https://www.vobiz.ai/in/products/sip-trunking/)

**REPORTED:** The owner reported a confidential exception for the prior exact dated pilot. **UNKNOWN:** Whether another limited pilot would be approved, number retention after trial, generic trial credit expiry and how long any low-value wallet funding is valid. The actual process is carrier account approval, with no publicly verified blanket exception.

### Plivo

**VERIFIED:** India Professional is usage-based, with Domestic SIP published at ₹0.38/min and ₹200/month; India 30/30 billing is documented. Carrier has a self- or partner-managed 140 onboarding with Tata DLT PE/TM, GST proof, TM declaration and header review. Official guidance explains separate number series for voice purpose and DND/consent. Standard trunking makes a BYOC migration plausible. Ask for confirmation that the approved 140 number can pass on the same SIP path that LiveKit Mumbai uses. Check wallet minimum, retention and missed call charging before comparing quotes. [SIP pricing](https://www.plivo.com/sip-trunking/pricing/in/) · [140 provisioning](https://www.plivo.com/docs/voice/concepts/140-series-provisioning) · [Billing](https://www.plivo.com/docs/faq/billing-and-invoices/billing-concepts)

### Exotel

**VERIFIED:** General business phone package is ₹9,999 with ₹4,999 rental and ₹5,000 credits in the published offer. It advertises a trial with virtual number testing, and separately sells voice/audio streaming. Neither a successful test nor a transactional onboarding letter approves promotional calls. Commercial AI voice guidance distinguishes required route registration. Confirm India 140 provisioning, standard SIP or only streaming API, STT/carrier fee, credit validity, KYC and direct LiveKit handoff with sales. [Pricing](https://exotel.com/pricing/business-phone-system/) · [Trial](https://support.exotel.com/support/solutions/articles/3000019921-i-have-an-exotel-trial-account-how-do-i-test-it-out-or-how-do-i-get-started-with-my-exotel-trial-) · [AI deployment guidance](https://next.exotel.com/blog/dlt-compliance-ai-voice-calling-india/)

### Twilio and Telnyx

**VERIFIED, Twilio:** The India guide supports outbound to India using an international originating number and disallows verified +91 originating caller ID for the published route. It has robust APIs, TwiML, SIP/LiveKit integrations and a trial, but this India route cannot substitute for a domestic 140 pilot. Do not recommend it to alter caller identity or congestion policy. [India guidelines](https://static1.twilio.com/en-us/guidelines/in/voice) · [Caller ID restriction](https://help.twilio.com/articles/57566259695003)

**VERIFIED, Telnyx:** Offers Indian mobile provisioning and Mumbai SIP anchoring, including two-way voice. Authentication, codecs, CDR and dynamics are mature in general SIP. Phone ordering and verification are tier-restricted. Its India DID onboarding references address and GST documentation; eligibility can vary by type of number. **UNKNOWN:** Appropriate promotional 140 origination, personal or sole proprietor eligibility for that route, current trial Indian domestic permissions and fees. Geographic/mobile inventory and native Voice AI do not establish promotion clearance. [India products](https://telnyx.com/landing/india) · [India requirements](https://support-v2.telnyx.com/en/articles/3739465-india-did-requirements) · [Ordering tiers](https://support.telnyx.com/en/articles/10715715-phone-number-ordering-restrictions)

### Bolna and managed platforms

**VERIFIED:** Bolna is a voice AI platform, not a replacement carrier account by itself. It documents bring-your-own telephony, wallet plans, trial credits, and carrier/AI compliance separation. PAYG credits $10–$5,000 and list from ₹5.52/min, with telephony and platform fees potentially additional as stated in the pricing FAQ. Pilot packs are $300/$500. Published $5 signup credits are an experimentation allowance, not a commercial-calling number or approval. BYOK can control model selection but replacing the managed agent changes Priya’s execution and tool integration. [Pricing](https://www.bolna.ai/pricing) · [Outbound and telephony](https://www.bolna.ai/ai-outbound-calling)

**VERIFIED:** MyOperator sells managed business voice and AI plans. Knowlarity and Ozonetel sell India cloud/contact-centre services. Their public product plans and promotional marketing do not establish per-minute 140 availability on a one-number BYOC account. Ask whether SIP can be provisioned without buying AI hosting or seats, whether they expose carrier CDRs, and whether promotional consent/CLI can be verified for an incorporated or sole-proprietor PE. [MyOperator pricing](https://myoperator.com/pricing) · [Knowlarity pricing](https://www.knowlarity.com/pricing/voice) · [Ozonetel Asia](https://ozonetel.com/pricing-asia/)

### Airtel IQ and Tata

**VERIFIED:** Airtel IQ sells Indian enterprise programmable cloud voice and has official DLT commercial calling guidance. Airtel IQ Reach self-serve materials mainly describe marketing communications. This does not verify prepaid self-serve SIP 140. Tata Smartflo lists usage-based C2C and voice streaming. Tata Communications Kaleyra lists programmable voice including outbound. Both are credible scale quote requests. For a five-call launch, wallet minimum/GST/specific number charges and LiveKit BYOC remain unverified. [Airtel voice](https://www.airtel.in/b2b/cloud-telephony) · [Airtel voice guidance](https://www.airtel.in/business/commercial-communication/assets/documents/Help_Modules/TRAI_Directive_For_Voice.pdf) · [Tata Smartflo](https://www.tatatelebusiness.com/features/smartflo-outbound-calling/) · [Kaleyra Voice](https://www.tatacommunications.com/kaleyra/cpaas/voice)

## Before accepting a quote

Ask for the exact originating number and registered use on the proposed AI SIP route; one-DID availability; PE/DLT/telemarketer ownership; test and promotional cutover; billing per leg and pulse; unanswered/ringing charges; taxes/upfront/expiry/refund; geographic/media anchoring; codec, SIP auth and CDR export; max CPS and simultaneous calls; inbound callback support and porting; outage and stop semantics. Measure P50/P95 answer-to-first-audio, barge-in cutoff and drop/timeout rates with explicitly authorised tests after onboarding. None was measured during this audit.

**INFERRED:** There is a usage-based analog to a SIM top-up for a verified CPaaS account. There is no verified consumer prepaid SIM equivalent for promotional automation. A GSM modem can dial electronically, but hardware routing does not supply legal approval, number-series assignment or DND enforcement. Do not use or recommend consumer SIM automation as a workaround.
