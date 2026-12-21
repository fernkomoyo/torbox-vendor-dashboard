from __future__ import annotations

from urllib.parse import quote


def render_addon_urls(
    url_template: str,
    *,
    api_token: str,
    email: str | None = None,
    stremio_email: str | None = None,
) -> tuple[str, str]:
    """
    Render a Stremio addon manifest URL and its stremio:// install deep link from a template.

    Supported placeholders:
      - {api_token} (required)
      - {email} (optional, URL-encoded)
      - {stremio_email} (optional, URL-encoded)
    """
    if "{api_token}" not in url_template:
        raise ValueError("Template is missing the required {api_token} placeholder.")

    rendered = url_template.replace("{api_token}", quote(api_token.strip(), safe=""))
    if "{email}" in rendered:
        rendered = rendered.replace("{email}", quote((email or "").strip(), safe=""))
    if "{stremio_email}" in rendered:
        rendered = rendered.replace(
            "{stremio_email}", quote((stremio_email or email or "").strip(), safe="")
        )

    if rendered.startswith("stremio://"):
        stremio_link = rendered
        manifest_url = "https://" + rendered[len("stremio://") :]
    elif rendered.startswith("https://"):
        manifest_url = rendered
        stremio_link = "stremio://" + rendered[len("https://") :]
    elif rendered.startswith("http://"):
        manifest_url = rendered
        stremio_link = "stremio://" + rendered[len("http://") :]
    else:
        manifest_url = rendered
        stremio_link = f"stremio://{rendered}"

    return manifest_url, stremio_link
