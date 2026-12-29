import unittest
from src.ingest.github_loader import GitHubLoader


class TestGitHubLoader(unittest.TestCase):

    def setUp(self):
        self.loader = GitHubLoader()

    def test_repo_ending_with_i(self):
        url = "https://github.com/go-chi/chi"

        self.assertEqual(
            self.loader.normalize_github_url(url),
            url,
        )

    def test_commons_cli(self):
        url = "https://github.com/apache/commons-cli"

        self.assertEqual(
            self.loader.normalize_github_url(url),
            url,
        )

    def test_git_suffix(self):
        self.assertEqual(
            self.loader.normalize_github_url(
                "https://github.com/go-chi/chi.git"
            ),
            "https://github.com/go-chi/chi",
        )

    def test_ssh_url(self):
        self.assertEqual(
            self.loader.normalize_github_url(
                "git@github.com:go-chi/chi.git"
            ),
            "https://github.com/go-chi/chi",
        )

    def test_trailing_slash(self):
        self.assertEqual(
            self.loader.normalize_github_url(
                "https://github.com/go-chi/chi/"
            ),
            "https://github.com/go-chi/chi",
        )


if __name__ == "__main__":
    unittest.main()