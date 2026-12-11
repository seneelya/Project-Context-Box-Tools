"""tsconfig `paths`/`baseUrl` aliases: outgoing deps resolve, consumers are found,
dotted file names (`users.service.ts`) match, JSONC (comments, trailing commas) is read."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from find_code_usage.handlers.ts_handler import TypeScriptHandler  # noqa: E402
from find_code_usage.resolvers.ts_resolver import TypeScriptResolver  # noqa: E402
from find_code_usage.ts_paths import expand_alias  # noqa: E402

TSCONFIG = """{
  // comment with "quotes" and a // slash
  "compilerOptions": {
    "baseUrl": "./",
    "paths": { "@/*": ["src/*"], },
  },
}
"""


def _project(tmp_path):
    (tmp_path / "tsconfig.json").write_text(TSCONFIG, encoding="utf-8")
    users = tmp_path / "src" / "users"
    auth = tmp_path / "src" / "auth"
    users.mkdir(parents=True)
    auth.mkdir(parents=True)
    (users / "users.service.ts").write_text("export class UsersService {}\n", encoding="utf-8")
    (auth / "login.service.ts").write_text(
        "import { UsersService } from '@/users/users.service';\nimport { x } from '@nestjs/common';\n",
        encoding="utf-8")
    return users / "users.service.ts", auth / "login.service.ts"


def test_alias_expands_and_ignores_packages(tmp_path):
    _, login = _project(tmp_path)
    assert expand_alias("@/users/users.service", str(login.parent))[0].endswith(
        os.path.join("src", "users", "users.service"))


def test_resolver_resolves_alias_import_not_package(tmp_path):
    users, login = _project(tmp_path)
    res = TypeScriptResolver().resolve_imports(str(login), str(tmp_path))
    by_module = {r.module_name: r.resolved_path for r in res}
    assert os.path.samefile(by_module["@/users/users.service"], users)
    assert by_module["@nestjs/common"] is None


def test_consumer_matches_dotted_filename_via_alias(tmp_path):
    users, login = _project(tmp_path)
    h = TypeScriptHandler()
    assert h.matches_target("@/users/users.service", set(), str(login), str(users))
    assert not h.matches_target("@/users/other", set(), str(login), str(users))
    # relative import of a dotted name must match too (was broken by splitext)
    assert h.matches_target("./users.service", set(), str(users.parent / "x.ts"), str(users))
