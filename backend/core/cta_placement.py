"""DOM-based CTA placement classification (header, hero/banner, card, etc.)."""

from typing import Any

CTA_PLACEMENT_JS = """(el) => {
  const clean = (t) => String(t || '').replace(/\\s+/g, ' ').trim().toLowerCase();
  const ancestorBlob = () => {
    let tags = '';
    let blob = '';
    let cur = el;
    let depth = 0;
    while (cur && depth < 12) {
      const tag = (cur.tagName || '').toLowerCase();
      tags += ' ' + tag;
      const cls = clean(cur.getAttribute?.('class') || '');
      const id = clean(cur.getAttribute?.('id') || '');
      const al = clean(cur.getAttribute?.('aria-label') || '');
      blob += ' ' + tag + ' ' + cls + ' ' + id + ' ' + al;
      cur = cur.parentElement;
      depth++;
    }
    return { tags, blob };
  };
  const { tags, blob } = ancestorBlob();

  const closest = (sel) => (el.closest ? el.closest(sel) : null);

  const slide = closest(
    '[data-swiper-slide-index], [data-slick-index], .swiper-slide, .slick-slide, [data-slide], [class*="slide"]'
  );
  const carousel = closest('.swiper, .slick-slider, [class*="carousel"], [class*="slider"]');
  if (slide || carousel) return 'carousel';

  if (/\\bfooter\\b/.test(blob) || tags.includes(' footer')) return 'footer';

  if (
    tags.includes(' header') ||
    tags.includes(' nav') ||
    /\\b(header|nav|navbar|navigation|top-?bar|topbar|site-?menu|mega-?menu)\\b/.test(blob)
  ) {
    return 'header_nav';
  }

  if (/\\b(sidebar|aside|widget-column)\\b/.test(blob) || tags.includes(' aside')) {
    return 'sidebar';
  }

  if (/\\b(card|profile|doctor|physician|team-member|listing-item|product-card|tile|grid-item)\\b/.test(blob)) {
    return 'card_listing';
  }

  if (/\\b(hero|banner|jumbotron|masthead|promo|cta-section|call-to-action|above-fold|splash)\\b/.test(blob)) {
    return 'hero_banner';
  }

  try {
    const st = window.getComputedStyle(el);
    if (st && (st.position === 'fixed' || st.position === 'sticky')) {
      const rect = el.getBoundingClientRect();
      const vh = window.innerHeight || document.documentElement.clientHeight || 600;
      if (rect.top < 72) return 'header_nav';
      if (rect.bottom > vh - 72) return 'sticky_bar';
    }
  } catch (e) {}

  const rect = el.getBoundingClientRect();
  const vh = window.innerHeight || document.documentElement.clientHeight || 800;
  const inUpperViewport =
    rect.width > 0 &&
    rect.height > 0 &&
    rect.top >= 0 &&
    rect.top < vh * 0.5 &&
    rect.bottom > 0;

  if (inUpperViewport) {
    const section = closest('main section, section, [role="main"]');
    if (section) {
      const h = section.querySelector && section.querySelector('h1, h2');
      const ht = h ? clean(h.innerText || h.textContent) : '';
      if (ht && ht.length >= 3) return 'hero_banner';
    }
    if (rect.top < vh * 0.42 && !/\\b(card|sidebar|widget)\\b/.test(blob)) {
      return 'hero_banner';
    }
  }

  return 'body';
}"""

CTA_PLACEMENT_LABELS: dict[str, str] = {
    "header_nav": "Header CTA",
    "hero_banner": "Hero / Banner CTA",
    "footer": "Footer CTA",
    "card_listing": "Card CTA",
    "carousel": "Carousel CTA",
    "sticky_bar": "Sticky bar CTA",
    "sidebar": "Sidebar CTA",
    "body": "Body CTA",
}


def cta_placement_display_label(placement_id: str) -> str:
    """Human-readable placement label for audit evidence and UI metadata."""
    pid = (placement_id or "").strip().lower()
    if not pid:
        return CTA_PLACEMENT_LABELS["body"]
    return CTA_PLACEMENT_LABELS.get(pid, pid.replace("_", " ").title())


async def read_cta_placement(element: Any) -> str:
    """Classify CTA placement from DOM ancestors and viewport position."""
    try:
        pid = await element.evaluate(CTA_PLACEMENT_JS)
        if isinstance(pid, str) and pid.strip():
            return pid.strip().lower()
    except Exception:
        pass
    return "body"
