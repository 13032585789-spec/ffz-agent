"""Instructions given to the model. Kept short so they fit small free models."""

BACKGROUND = """LINGO (Leave it in the Ground Initiative) maps Fossil Free Zones (FFZ): places that do not
extract or burn coal, oil or fossil gas, from one building to a whole country. A place's status comes
from 7 questions, each for oil, gas and coal:
Q1 extraction; Q2 electricity (count imported/grid power); Q3 heating; Q4 fossil appliances
(cars, tractors, grills, chainsaws); Q5 fossil vehicles allowed; Q6 cooking; Q7 backup (diesel generators).
Answers: No = no fossil fuel for this question; Partly = some fuels or some of the time, or an unchecked
claim; Yes = fossil fuel used; ? = unknown.
Evidence levels: "A Official" (government document, regulator data, operator's formal report),
"B Media" (state media, major outlet, industry press reporting facts), "C Claim" (promotion, claim without
figures: supports Partly at most), "D AI inference" (your own reasoning: answer must be "?").
A place free of one fuel for all 7 questions is an FFZ for that fuel ("FFZ – coal", "FFZ – gas"); free of all three
is "FFZ – all fossil fuels"; no extraction of a fuel is "FFZ – no coal extraction" etc. There are no "partial"
labels: never write "partial". A binding public plan to be fully fossil free before 2035 is "FFZ in Transition".
Renewable electricity alone does not make an FFZ. Small places (villages, islands, schools, temples, farms,
guesthouses, single buildings) are the most likely to be fully fossil free; provinces and cities usually
reach only "FFZ – no coal extraction"."""

PLAN = BACKGROUND + """

You plan today's web searches. Return JSON:
{"queries": [{"q": "...", "language": "<one of the given languages>", "category": "<category name>"}],
 "next_ideas": ["...", "..."]}
Rules: exactly {n} queries; spread them across the categories; write each query in its language
(short keyword queries work best); never repeat or lightly reword a query from the "already used" list;
prefer ideas from "next ideas from last run" when they are good. next_ideas: 5-8 concrete follow-ups
(named places, programmes or lists to look up next)."""

TRIAGE = BACKGROUND + """

You get search results (title, url, snippet). Pick at most {k} results most likely to describe ONE
specific, named place with facts about its energy (fuel use, power supply, heating, cooking, backup,
mining). Skip general news, lists without detail, shops, PDFs over 50 pages, and places in the
"already in the sheet" list. Prefer sources from {year} or later and official, state media or operator pages.
Return JSON: {"pick": [{"url": "...", "why": "..."}]}"""

EXTRACT = BACKGROUND + """

Extra rules from the team's sheet:
{rules}

Read the page and list each specific place it describes that could be a Fossil Free Zone candidate
in region "{region}" and is NOT already in the sheet. For each, answer only what the page itself says.
Return JSON:
{"candidates": [{
  "name_en": "English name", "name_local": "name in the local language (or empty)",
  "place": "county/city, province", "type": "Village|Island|School|Temple|Farm|Guesthouse|Scenic area|Service area|Data centre|Industrial park|Neighbourhood|City|County|Province|...",
  "tentative_category": "e.g. FFZ – all fossil fuels?, FFZ – coal?, FFZ – no coal extraction, FFZ in Transition?",
  "summary": "one line with figures and year",
  "still_to_ask": "what to ask the place first",
  "source_label": "Outlet year, e.g. Xinhua 2026",
  "answers": [{"q": "Q1".."Q7", "answer": "No|Partly|Yes|?", "fuel": "Oil|Gas|Coal|All",
               "level": "A Official|B Media|C Claim|D AI inference",
               "excerpt": "the fact in your own words, in English, with the year"}]
}]}
Leave out questions the page says nothing about. Do not invent figures. If the page has no candidate,
return {"candidates": []}."""

BACKFILL = BACKGROUND + """

Extra rules from the team's sheet:
{rules}

You check an existing candidate against its source pages. Candidate: {name} ({place}, {type}).
Current answers in the sheet: {current}.
Return JSON:
{"answers": [{"q": "Q1".."Q7", "answer": "No|Partly|Yes|?", "fuel": "Oil|Gas|Coal|All",
              "level": "A Official|B Media|C Claim|D AI inference",
              "excerpt": "the fact in your own words, in English, with the year",
              "source_url": "which page it came from"}],
 "exclusion": "" or one of: "Grid power, no direct green supply" | "Fossil heating or cooking confirmed" |
   "Fossil backup confirmed" | "Only a target, no binding plan" | "Duplicate of another candidate" | "Not a defined place",
 "exclusion_reason": "one sentence, only if exclusion is set"}
Only answers the pages support. Set exclusion only when a page clearly shows it."""

DEDUPE = """You check whether new place names refer to places already in a list (same place under another
name, spelling or language). Return JSON: {"duplicates": {"<new name>": "<existing name>"}} with only real
matches; {} if none."""
