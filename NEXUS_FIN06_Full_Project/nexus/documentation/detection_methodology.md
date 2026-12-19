# NEXUS Detection Methodology

1. **Ground-Truth Isolation:** `Account.ground_truth_label` and `Transaction.ground_truth_pattern` are strictly excluded from all feature extraction and scoring functions.
2. **TRACEWEAVE Indicators:**
   - Out-degree / In-degree fan-out (splitting) and fan-in (convergence)
   - Rapid pass-through velocity (short time delta between incoming and outgoing transfers)
   - Multi-hop cross-bank reachability
   - Incoming/outgoing flow ratio
3. **MERCHANTSHIELD Adjustments:**
   - Evaluates observed daily volume, ticket size, counterparty diversity, and business-hours bias against expected merchant profile.
   - Applies a **Legitimate Hub Protection Score** adjustment when activity matches expected legitimate business patterns, without erasing strong suspicious evidence.
4. **Unified Risk Bands (Configurable):**
   - Low: 0–29 | Medium: 30–59 | High: 60–79 | Critical: 80–100
