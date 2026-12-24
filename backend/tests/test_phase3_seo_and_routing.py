from pathlib import Path

from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import create_app


def test_prerendered_seo_robots_sitemap_og_and_real_404(tmp_path, monkeypatch):
    repo_root = Path(__file__).resolve().parents[2]
    dist_dir = repo_root / "dist"
    if not (dist_dir / "index.html").is_file():
        return

    db_file = tmp_path / "seo_routing_test.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file}")
    monkeypatch.setenv("SERVE_FRONTEND_DIST", "true")
    get_settings.cache_clear()

    try:
        app = create_app()
        with TestClient(app) as client:
            robots = client.get("/robots.txt")
            assert robots.status_code == 200
            assert "Sitemap: https://auvyrix.vercel.app/sitemap.xml" in robots.text

            sitemap = client.get("/sitemap.xml")
            assert sitemap.status_code == 200
            assert "https://auvyrix.vercel.app/news" in sitemap.text

            og_img = client.get("/og-image.png")
            assert og_img.status_code == 200
            assert og_img.content.startswith(b"\x89PNG\r\n\x1a\n")

            home = client.get("/")
            assert home.status_code == 200
            assert "<title>Auvyrix — Personalized Editorial News Subscriptions</title>" in home.text
            assert 'property="og:image" content="https://auvyrix.vercel.app/og-image.png"' in home.text
            assert 'name="robots" content="noindex' not in home.text

            news = client.get("/news")
            assert news.status_code == 200
            assert "<title>Latest Collected Stories — Auvyrix News Feed</title>" in news.text
            assert '<link rel="canonical" href="https://auvyrix.vercel.app/news"' in news.text

            for token_path in ("/verify-email/sample-token", "/unsubscribe/sample-token", "/reset-password/sample-token"):
                resp = client.get(token_path)
                assert resp.status_code == 200
                assert 'name="robots" content="noindex, nofollow"' in resp.text

            admin_page = client.get("/admin")
            assert admin_page.status_code == 200
            assert 'name="robots" content="noindex, nofollow"' in admin_page.text

            not_found = client.get("/unknown-route-that-should-404")
            assert not_found.status_code == 404
            assert "404" in not_found.text
            assert 'name="robots" content="noindex, nofollow"' in not_found.text
    finally:
        get_settings.cache_clear()
