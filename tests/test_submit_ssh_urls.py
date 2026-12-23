"""SSH transport URLs must become public links and gh-compatible slugs."""

import pytest

from swebench.submit._git import git, origin, slug, to_https


@pytest.mark.parametrize(
    "remote",
    [
        "ssh://git@github.com/Owner/Repo.git",
        "ssh://github.com/Owner/Repo.git",
        "ssh://git@github.com:22/Owner/Repo.git",
    ],
)
def test_ssh_uri_normalizes_to_a_public_github_link(remote):
    assert to_https(remote) == "https://github.com/Owner/Repo"
    assert slug(remote) == "Owner/Repo"


def test_origin_reads_an_ssh_uri_from_a_real_git_checkout(tmp_path):
    git(tmp_path, "init", "-q")
    git(tmp_path, "remote", "add", "origin", "ssh://git@github.com:22/Owner/Repo.git")
    public_url = origin(tmp_path)
    assert public_url == "https://github.com/Owner/Repo"
    assert slug(public_url) == "Owner/Repo"


@pytest.mark.parametrize(
    ("remote", "public_url"),
    [
        (
            "ssh://git@gitlab.example:2222/group/repo.git",
            "https://gitlab.example/group/repo",
        ),
        (
            "ssh://git@[2001:db8::1]:22/group/repo.git",
            "https://[2001:db8::1]/group/repo",
        ),
    ],
)
def test_ssh_transport_ports_do_not_leak_into_public_links(remote, public_url):
    assert to_https(remote) == public_url


@pytest.mark.parametrize(
    ("remote", "public_url"),
    [
        ("git@github.com:Owner/Repo.git", "https://github.com/Owner/Repo"),
        ("https://github.com/Owner/Repo.git", "https://github.com/Owner/Repo"),
        (
            "https://gitlab.example/group/subgroup/repo.git",
            "https://gitlab.example/group/subgroup/repo",
        ),
        ("/local/remote.git", "/local/remote"),
    ],
)
def test_existing_remote_forms_are_preserved(remote, public_url):
    assert to_https(remote) == public_url
