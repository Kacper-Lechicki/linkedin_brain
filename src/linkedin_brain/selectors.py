"""LinkedIn CSS selectors — single source of truth for DOM queries.

When LinkedIn changes their HTML structure, update selectors here.
All scraping code references these constants instead of inline selectors.

Last verified: 2026-04-08

NOTE on the profile page (new React-based UI):
  LinkedIn's profile page now uses hashed/obfuscated CSS classes (e.g.
  "c8518d59 ced1658e ...") that change across deploys. Selectors below
  rely on semantic attributes (componentkey patterns, data-testid,
  aria-label, tag hierarchy) rather than class names for stability.

  Experience, Education, and Skills sections are lazy-loaded and may
  not be present in the initial HTML. A scroll or API-based approach
  may be needed to capture them reliably.

NOTE on the activity page (Ember-based feed):
  The activity/posts page still uses the older Ember component system
  with stable BEM-style class names (feed-shared-update-v2,
  update-components-actor, social-details-social-counts, etc.).
"""

# ---------------------------------------------------------------------------
# Profile page: linkedin.com/in/<slug>/
# ---------------------------------------------------------------------------
PROFILE: dict[str, str] = {
    # Name: usually h1 in modern profile UI; keep h2 fallback for variants.
    # We target Topcard first, then anonymized or generic heading variants.
    "name": (
        'section[componentkey*="Topcard"] h1, '
        'section[componentkey*="Topcard"] h2, '
        'h1[data-anonymize="person-name"], '
        "main h1"
    ),

    # Headline: first <p> sibling after the name's containing div.
    # In the new UI it's a plain <p> tag right after the name block,
    # inside the same Topcard section.
    "headline": (
        'section[componentkey*="Topcard"] h2 ~ p'
    ),

    # Location: appears as a <p> inside a flex row below headline.
    # The location text is the first <p> inside a container that also
    # holds the "contact info" link. We use the edit-overlay URL as anchor.
    # Fallback: Topcard section, 3rd distinct <p> from the top.
    "location": (
        'section[componentkey*="Topcard"] '
        'a[href*="overlay/contact-info"]'
    ),
    # Helper: grab the <p> that is a *sibling* of the contact-info link's
    # parent. Parsing code should walk up to the parent <div> and pick the
    # first <p> child — that holds the location string (e.g. "Polska").
    "location_container": (
        'section[componentkey*="Topcard"]'
    ),

    # About section: uses componentkey ending in "About".
    # The actual text lives in a <span data-testid="expandable-text-box">.
    "about": (
        'section[componentkey*="About"] [data-testid="expandable-text-box"]'
    ),

    # Experience, Education, Skills — these sections are NOT present in the
    # initial server-rendered HTML of the new profile UI. They are
    # lazy-loaded as the user scrolls. The selectors below are best-effort
    # for when the full DOM is available (e.g. after Playwright scrolls).
    #
    # The new UI no longer uses #experience / #education / #skills anchors
    # or pvs-list / artdeco-list.  If the sections ARE rendered, they
    # appear as <section componentkey="...Experience">, etc.
    "experience_section": (
        'section[componentkey*="Experience"]'
    ),
    "experience_item": (
        'section[componentkey*="Experience"] li'
    ),
    "education_section": (
        'section[componentkey*="Education"]'
    ),
    "education_item": (
        'section[componentkey*="Education"] li'
    ),
    "skills_section": (
        'section[componentkey*="Skill"]'
    ),
    "skill_item": (
        'section[componentkey*="Skill"] li'
    ),
}

#
# ---------------------------------------------------------------------------
# Profile "details" pages (more stable than the main profile for lists):
#   /in/<slug>/details/experience/
#   /in/<slug>/details/education/
#   /in/<slug>/details/skills/
# ---------------------------------------------------------------------------
#
# LinkedIn frequently lazy-loads or hides these sections on the main profile
# page. The dedicated details pages usually render full lists.
PROFILE_DETAILS: dict[str, str] = {
    # A best-effort list item selector for the details rail.
    # Observed variants include pvs-list__paged-list-item / pvs-list__item.
    "list_item": (
        "main li.pvs-list__paged-list-item, "
        "main li.pvs-list__item, "
        "main li"
    ),
}


# ---------------------------------------------------------------------------
# Activity page: linkedin.com/in/<slug>/recent-activity/shares/
# ---------------------------------------------------------------------------
POSTS: dict[str, str] = {
    # Post container:
    # - primary: feed-shared-update-v2 with data-urn
    # - fallback: role="article" variant without data-urn
    # This helps collect older/alternate card variants.
    "container": (
        'div.feed-shared-update-v2[data-urn], '
        'div.feed-shared-update-v2[role="article"]'
    ),

    # Post text content: nested inside
    # update-components-text > span.break-words.
    "content": (
        'div.update-components-text span.break-words'
    ),

    # Reactions count: two variants observed:
    #   1) Simple count in
    #      <span class="social-details-social-counts__reactions-count">
    #   2) Social-proof with fallback number in
    #      <span data-social-proof-fallback="" class="...fallback-number">
    # The button wrapping them carries an aria-label with the count.
    "reactions": (
        'button[data-reaction-details]'
    ),
    # More specific sub-selectors the parsing code can try in order:
    "reactions_count_simple": (
        'span.social-details-social-counts__reactions-count'
    ),
    "reactions_count_social_proof": (
        'span[data-social-proof-fallback]'
    ),

    # Comments count: <li> with class social-details-social-counts__comments
    # contains a <button> whose aria-label and inner <span> hold the count.
    "comments": (
        'li.social-details-social-counts__comments button'
    ),

    # Date / time ago: lives inside update-components-actor__sub-description.
    # The accessible (visually-hidden) <span> contains the full text like
    # "2 godziny temu • Widoczne dla każdego na i spoza LinkedIn".
    # The aria-hidden <span> has the short form like "2 h •".
    "date": (
        'span.update-components-actor__sub-description '
        'span.visually-hidden'
    ),
}
