# Decision 0006: Product research and explainable ranking (v0.7)

Date: 2026-12-10
Status: Accepted

## Context

Product research must use evidence from data the seller actually
has: synced orders, listings, reviews the seller imported, and
supplier records. No live marketplace trend feed exists in this
build, and no exact seven day sold count is available from the
marketplace APIs.

## Decision

- Research is computed from stored data only: orders and order
  items, listings, imported product reviews, supplier mappings and
  supplier products, the latest profit calculation, and inventory
  levels. Every dimension records whether its input was available.
  Unavailable inputs give a null dimension score and are listed in
  `missing_data_json`. They never get a guessed score.
- Sales velocity is units sold per day from orders with an
  `ordered_at` in the window. Seven day demand is reported only
  when orders exist in the last seven days; otherwise it is
  unavailable. Trend momentum compares velocity in the last 7 days
  with velocity in the 7 days before that; either window empty
  means momentum is unavailable.
- Review analysis uses imported reviews only. With no imported
  reviews, the review dimension is unavailable. Reviews are
  imported by CSV with a product SKU, a rating of 1 to 5, and an
  optional source, title, body, reviewer, and date.
- eBay trend discovery is category aggregates over the seller's own
  stored eBay listings and orders: units sold, listing count, and
  median price per category, with a data availability note. It is
  not a live eBay trend feed and is labelled as such.
- Text similarity is deterministic token Jaccard similarity on
  normalized titles (lowercase, punctuation removed, stopwords kept
  out only by the token set itself, no stemming). A score of 0.85
  or above is a duplicate candidate; 0.6 or above is a supplier
  match candidate.
- Image similarity is a perceptual hash: each image is reduced to
  an 8 by 8 grayscale average hash (64 bits) with Pillow. Two
  images are similar when their Hamming distance is 10 or less.
  Exact byte matches are also reported (SHA-256). Images that are
  not PNG or JPEG, or that cannot be decoded, get no hash and are
  recorded as unhashable, never as similar. This is a perceptual
  hash, not AI image understanding.
- Ranking dimensions and weights (weights sum to 1.00):
  demand 0.20, sales velocity 0.15, trend momentum 0.10,
  competition 0.10, exact supplier match 0.10, supplier
  availability 0.10, shipping 0.05, profitability 0.10, returns
  risk 0.05, compliance risk 0.03, data confidence 0.02.
  Competition, returns risk, and compliance risk are inverted:
  a higher score means a better position for the seller.
  Each dimension is 0 to 100 or null. The total is the weighted
  mean over available dimensions only, renormalized by the weight
  of the available dimensions. Confidence is the share of total
  weight that was available. A product with no available dimension
  has no total score, only a note that no evidence exists.
- Dimension mappings are fixed and written in
  `app/intelligence/research.py`: demand is linear in units sold
  in 30 days (20 units = 100); velocity is linear in units per day
  (2 per day = 100); momentum maps -1..1 to 0..100; competition
  starts at 100 and loses 5 per other listing in the category,
  floored at 0; supplier match is best mapping confidence times
  100; availability is the in-stock share of mapped supplier
  products times 100; shipping is 100 at 3 days or less, 70 at 7,
  40 at 14, 20 above 14; profitability is linear in margin
  (40 percent = 100, 0 percent = 0, negative = 0); returns risk
  is 100 when the return allowance is 2 percent of price or less
  and 0 at 15 percent or more, linear between; compliance risk is
  a completeness score (GTIN, category, description, brand each
  worth 25) and is labelled completeness, not legal compliance.
- Product identification: GTINs are validated with the check
  digit (GTIN-8/12/13/14). SKUs are normalized by trimming and
  uppercasing. UPC and EAN are stored as given after trimming and
  are treated as GTIN forms for matching. Deduplication candidates
  are: same GTIN, same normalized SKU, or text similarity 0.85 or
  above with the same brand or category.
