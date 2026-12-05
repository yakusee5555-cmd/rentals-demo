# Local SEO extension — 27 area drafts

Open `site/locations/index.html` or navigate to Locations from the homepage. Each area has its own static URL, title and description, breadcrumb, local handover guidance, area-specific FAQs, relevant catalogue cars, related area and guide links, and a quote form with the area selected. 27 area pages (15 expanded + 12 new), 87 routes total plus a custom 404 document. Existing services and fleet remain intact.

## Prioritize launch by actual coverage
Start with Hinjewadi, Wakad, Baner, Balewadi, Kharadi, Wagholi, Viman Nagar, Hadapsar, Magarpatta and Pune Airport **only where the operator can substantiate service**. These are editorial priorities, not measured search volumes. Do not publish both broad PCMC and more specific Pimpri/Chinchwad pages unless each has sufficiently distinct genuine information; otherwise consolidate or omit overlapping pages.

Public research: https://gogoselfdrivecar.in/ ; https://www.kspselfdrivecars.in/ ; https://sahyadrirideselfdrive.in/areas ; https://selfdrive.sahyadrirideselfdrive.in/ ; locality orientation: https://www.imptpune.in/areas/ ; https://www.imptpune.in/east-pune/ . The copy is original planning advice, not a competitor's service promise. Verify geographic references and local conditions before publication. Landmarks do not imply approved pickup or a branch.

## Approve a location
In `source/business.json`:
- Set real domain, verified contact, real public address and maps listing. Set production only after all required information is checked.
- Include the area in `approved_locations` and its exact route in `approved_routes`; also approve `/locations/` and `/`.
- Add a `location_details` object keyed by the exact name, with four non-empty **verified** string fields: `meeting` (real handover arrangements), `delivery` (actual availability, coverage and charges), `hours` (actual handover times), `local_proof` (unique customer-useful verified service history or local arrangements, without private customer details). Example structure, not business facts:

```json
{"location_details":{"Hinjewadi":{"meeting":"","delivery":"","hours":"","local_proof":""}}}
```

- Approve the actual vehicles and services, update real photos, rates and policies, and review FAQs to make sure they match actual service. Edit editorial drafts in `source/local_content.py`.
- Run `python source/build.py` from the project folder. Only approved areas appear in production; missing information causes the build to stop. Approved location pages receive self-referencing canonical URLs, three-level breadcrumb JSON-LD and Service markup referring to the single business identity. Sitemap includes only approved indexable routes. Do not create a Google Business Profile per landing page.
- Deploy `site/` via HTTPS and submit the generated sitemap through Search Console. Keep previews behind authentication; noindex is not access control. Confirm all links and HTTP status codes on the real host.

## QA
88 HTML documents including 404: validated H1, unique titles/descriptions, local links/assets, JSON-LD and XML syntax; 27 location forms have the correct default area and three FAQs. All previews noindex and sitemap empty. JS syntax checked. In-memory Chromium rendering (1440px Hinjewadi and 390px airport) showed no horizontal overflow; a two-day Swift inquiry calculated ₹7,998 indicative rent plus deposit subtotal and included Hinjewadi in the prepared message. Directory lists all 27 areas. Direct file navigation was blocked by the browser environment; live hosting, WhatsApp delivery, Search Console and Lighthouse not tested. Backend/real-time reservations remain out of scope of this static package.

Google guidance: https://developers.google.com/search/docs/essentials/spam-policies ; https://support.google.com/business/answer/7091 . Local pages can improve relevant organic visibility, but map ranking also depends on actual location, prominence and the Business Profile. No ranking guarantee.

Isolated synthetic production test: missing local facts blocked the build; one approved test location generated canonical, Service schema and sitemap entry, while unapproved location routes were omitted. Test data was discarded.
