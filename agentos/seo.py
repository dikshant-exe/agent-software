"""SEO infrastructure — sitemap.xml, robots.txt, meta tags, structured data."""

from __future__ import annotations

from typing import Optional

from . import config


class SEOMeta:
    """Page-level SEO metadata."""

    def __init__(
        self,
        *,
        title: str,
        description: str,
        path: str,
        image: Optional[str] = None,
        noindex: bool = False,
        canonical: Optional[str] = None,
    ):
        self.title = title
        self.description = description
        self.path = path
        self.image = image or config.SITE_OG_IMAGE
        self.noindex = noindex
        self.canonical = canonical or f"{config.APP_URL}{path}"

    def title_tag(self) -> str:
        return f"<title>{self._escape(self.title)}</title>"

    def meta_description(self) -> str:
        return f'<meta name="description" content="{self._escape(self.description)}">'

    def canonical_tag(self) -> str:
        return f'<link rel="canonical" href="{self._escape(self.canonical)}">'

    def og_tags(self) -> str:
        url = self._escape(self.canonical)
        title = self._escape(self.title)
        desc = self._escape(self.description)
        image = self._escape(self.image)
        return (
            f'<meta property="og:title" content="{title}">\n'
            f'<meta property="og:description" content="{desc}">\n'
            f'<meta property="og:type" content="website">\n'
            f'<meta property="og:url" content="{url}">\n'
            f'<meta property="og:image" content="{image}">\n'
            f'<meta property="og:site_name" content="{self._escape(config.SITE_TITLE)}">'
        )

    def twitter_tags(self) -> str:
        return (
            f'<meta name="twitter:card" content="summary_large_image">\n'
            f'<meta name="twitter:title" content="{self._escape(self.title)}">\n'
            f'<meta name="twitter:description" content="{self._escape(self.description)}">\n'
            f'<meta name="twitter:image" content="{self._escape(self.image)}">\n'
            f'<meta name="twitter:creator" content="{self._escape(config.SITE_TWITTER_HANDLE)}">'
        )

    def robots_tag(self) -> str:
        if self.noindex:
            return '<meta name="robots" content="noindex, nofollow">'
        return '<meta name="robots" content="index, follow">'

    def theme_color(self) -> str:
        return f'<meta name="theme-color" content="{config.SITE_THEME_COLOR}">'

    def all_tags(self) -> str:
        return "\n".join(
            [
                self.title_tag(),
                self.meta_description(),
                self.canonical_tag(),
                self.robots_tag(),
                self.theme_color(),
                self.og_tags(),
                self.twitter_tags(),
            ]
        )

    @staticmethod
    def _escape(value: str) -> str:
        return (
            value.replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace('"', "&quot;")
            .replace("'", "&#39;")
        )


def sitemap_xml(public_routes: list[str]) -> str:
    """Generate sitemap.xml for public routes only (no private app pages)."""
    lines = ['<?xml version="1.0" encoding="UTF-8"?>']
    lines.append('<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">')
    for route in public_routes:
        loc = f"{config.APP_URL}{route}"
        lines.append("  <url>")
        lines.append(f"    <loc>{loc}</loc>")
        lines.append(f"    <lastmod>{security_current_date()}</lastmod>")
        lines.append("    <changefreq>monthly</changefreq>")
        lines.append("    <priority>0.8</priority>")
        lines.append("  </url>")
    lines.append("</urlset>")
    return "\n".join(lines) + "\n"


def robots_txt() -> str:
    """robots.txt — allow public, disallow private app routes."""
    return (
        "User-agent: *\n"
        "Allow: /\n"
        "Disallow: /app/\n"
        "Disallow: /api/\n"
        "Disallow: /auth/\n"
        "Disallow: /dashboard/\n"
        "Disallow: /agents/\n"
        "Disallow: /workflows/\n"
        "Disallow: /approvals/\n"
        "Disallow: /audit/\n"
        "Disallow: /settings/\n"
        "Disallow: /admin/\n"
        "Sitemap: /sitemap.xml\n"
    )


def structured_data_organization() -> str:
    """Organization schema (factually justified only if org info is real)."""
    import json

    data = {
        "@context": "https://schema.org",
        "@type": "Organization",
        "name": config.SITE_TITLE,
        "url": config.APP_URL,
    }
    return f'<script type="application/ld+json">{json.dumps(data)}</script>'


def structured_data_software_application() -> str:
    """SoftwareApplication schema for the platform."""
    import json

    data = {
        "@context": "https://schema.org",
        "@type": "SoftwareApplication",
        "name": config.SITE_TITLE,
        "applicationCategory": "DeveloperTool",
        "operatingSystem": "Cross-platform",
        "url": config.APP_URL,
    }
    return f'<script type="application/ld+json">{json.dumps(data)}</script>'


def security_current_date() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).date().isoformat()


__all__ = [
    "SEOMeta",
    "sitemap_xml",
    "robots_txt",
    "structured_data_organization",
    "structured_data_software_application",
]
