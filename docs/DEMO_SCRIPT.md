# FrostLink – 3-Minute Hackathon Demonstration Script

**Pitch Hook:** *"FrostLink is not just a donation platform. It is a weather-aware humanitarian resource allocation network that intelligently identifies shortages, redistributes surplus resources, and verifies last-mile delivery."*

---

### Minute 0:00 – 0:40 | The Problem & Landing Page
1. Open the FrostLink Landing Page (`http://localhost:5173`).
2. Highlight the tagline: **"Every donation finds its way to someone who needs it."**
3. Scroll briefly to the **Live Humanitarian Relief Map** and **Interactive Cold-Wave Allocation Simulator** showing 1,000 people across Area A, B, and C, with only 730 blankets in the network.

### Minute 0:40 – 1:30 | WarmthOS Weather-Aware Urgency & AI Intake
1. Click **Sign In** and use 1-click demo login for **NGO (Area A)** (`ngo.areaa@frostlink.demo`).
2. Open **Relief Requests** → inspect **Area A (`REQ-AREA-A`)**: 400 people, 80 blankets on hand (320 deficit) at `-5.4°C`.
3. Click **Simulate -11°C Cold Wave** → show judges how WarmthOS dynamically recalculates the 0–100 urgency score with transparent 30/30/25/10/5 factor explanations.
4. Open **Intelligence Center** → show the **Cold-Wave Risk Indicators** (explicitly distinguished from official government warnings) and ask the **AI Relief Assistant**: *"Which areas need blankets urgently?"*

### Minute 1:30 – 2:25 | AidSync Surplus Redistribution & Safety Stock Protection
1. Switch to **NGO (Area C Hub)** (`ngo.areac@frostlink.demo`) or stay in **NGO Exchange**.
2. Open **NGO Exchange**: AidSync highlights that **Area C** holds **400 blankets** with **250 safety stock**, leaving **150 transferable surplus blankets**.
3. Click **Request Transfer** → **Approve & Reserve Stock**.
4. Show **Inventory**: Area C now shows `250 available` and `150 reserved`—safety stock is protected!

### Minute 2:25 – 3:00 | Volunteer Dispatch & Replay-Protected QR Verification
1. Switch to **Volunteer** (`volunteer@frostlink.demo`) → open **Deliveries** → click **Accept Assignment** on the new transfer delivery.
2. Click **Generate QR** to display the HMAC-signed, expiring verification QR code, then click **Open in QR Scanner**.
3. Verify the QR token → watch the delivery move to **Delivered**.
4. Click **Verify QR** a **second time** to prove **duplicate replay is blocked (`409 Conflict`)**.
5. Open **Analytics** or **Relief Requests** → show Area A's unmet demand automatically dropped from **320 to 170** (`57.5%` coverage) with zero negative inventory!
