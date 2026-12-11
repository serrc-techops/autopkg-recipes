"""Tests of the three OneDrive recipes. Nothing here runs AutoPkg or uses the network.

The recipes are read as property lists. Each step that names one of our
processors is compared with what that processor declares: the shared ones
(see ../../Win-SharedProcessors), the package tool's importer (see
../../Win-PcmanProcessors) and this folder's own OneDriveInfoProvider (tested in
test_info_provider.py). The other folders' tests are run separately.

The download is verified twice: by the SHA-256 of Microsoft's update feed
(ChecksumVerifier) and by its Authenticode signature (AuthenticodeVerifier, under
the pinned root microsoft-root-2010). The label is the signed file's own version
(WindowsExeVersion), which must equal the feed's currentversion. The tests check
the chain as a whole with the feed copy of tests/feed.xml and a stand-in for the
downloaded file.
"""
import importlib
import os
import plistlib
import re
import subprocess
import sys
import unittest
from unittest import mock

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
RECIPE_DIR = os.path.dirname(TESTS_DIR)
SHARED_DIR = os.path.join(os.path.dirname(RECIPE_DIR), "Win-SharedProcessors")
SHARED_TESTS_DIR = os.path.join(SHARED_DIR, "tests")
PCMAN_DIR = os.path.join(os.path.dirname(RECIPE_DIR), "Win-PcmanProcessors")
PCMAN_TESTS_DIR = os.path.join(PCMAN_DIR, "tests")
for folder in (SHARED_TESTS_DIR, RECIPE_DIR, TESTS_DIR):
    if folder not in sys.path:
        sys.path.insert(0, folder)

if PCMAN_TESTS_DIR not in sys.path:
    sys.path.insert(0, PCMAN_TESTS_DIR)

import _win_support  # noqa: E402,F401  (installs the autopkglib stand-in, imports the processors)
import _pcman_support  # noqa: E402,F401  (the stand-in for the package tool, and its processor)
import test_public_repository as shared_hygiene  # noqa: E402
import OneDriveInfoProvider as own  # noqa: E402

IDENTIFIER_PREFIX = "com.github.serrc-techops"
SHARED_PREFIX = IDENTIFIER_PREFIX + ".SharedProcessors/"
PCMAN_PREFIX = IDENTIFIER_PREFIX + ".PcmanProcessors/"
OWN_PROCESSOR = "OneDriveInfoProvider"
DOWNLOAD = os.path.join(RECIPE_DIR, "OneDrive-Win.download.recipe")
CIMIAN = os.path.join(RECIPE_DIR, "OneDrive.cimian.recipe")
PCMAN = os.path.join(RECIPE_DIR, "OneDrive.pcman.recipe")
README = os.path.join(RECIPE_DIR, "README.md")
PROVIDER_FILE = os.path.join(RECIPE_DIR, OWN_PROCESSOR + ".py")
FEED_COPY = os.path.join(TESTS_DIR, "feed.xml")
CORE_PROCESSORS = ("URLDownloader", "EndOfCheckPhase")
SUPPLIED_BY_THE_MACHINE = {"PcmanImporter": {"pcman_root"}}
NEVER_IN_A_RECIPE = ("pcman_root", "pcman_dry_run", "pcman_python", "pcman_path", "pcman_cimian_repo",
                     "pcman_config", "pcman_cimian_catalogs", "pcman_state_dir", "pcman_timeout")
SET_BY_CORE_STEPS = {"pathname", "url"}
HEX_64 = re.compile(r"(?i)(?<![0-9a-f])[0-9a-f]{64}(?![0-9a-f])")
# File names that recipes of other public repositories might have for the same program: the
# writer's guesses, NOT read in any repository. The README's step 2 / b is the real check.
NAMES_OF_OTHER_REPOSITORIES = ("OneDrive.download", "OneDrive.munki", "OneDrive.pkg", "MicrosoftOneDrive.download",
                               "OneDriveWin.download", "OneDrive-Windows.download")
LABEL = "26.213.1101.0009"
SIGNER = {"CN": "Microsoft Corporation", "O": "Microsoft Corporation", "L": "Redmond", "ST": "Washington", "C": "US"}
ROOT = "microsoft-root-2010"


def load(path):
    with open(path, "rb") as handle:
        return plistlib.load(handle)


def read(path):
    with open(path, "r", encoding="utf-8") as handle:
        return handle.read()


def flat(text):
    return re.sub(r"\s+", " ", text)


def processor_classes():
    classes = {OWN_PROCESSOR: own.OneDriveInfoProvider}
    for name in ("PcmanImporter", "CimianImporter", "ChecksumVerifier", "WindowsExeVersion", "AuthenticodeVerifier"):
        classes[name] = getattr(importlib.import_module(name), name)
    return classes


def named_steps(recipe):
    for step in recipe["Process"]:
        name = step["Processor"]
        if name.startswith(SHARED_PREFIX):
            yield name[len(SHARED_PREFIX):], step.get("Arguments", {})
        elif name.startswith(PCMAN_PREFIX):
            yield name[len(PCMAN_PREFIX):], step.get("Arguments", {})
        elif name == OWN_PROCESSOR:
            yield name, step.get("Arguments", {})


def step_of(recipe, suffix):
    steps = [step for step in recipe["Process"] if step["Processor"].endswith(suffix)]
    assert len(steps) == 1, suffix
    return steps[0]


def status_line():
    return flat([line for line in read(README).splitlines() if line.startswith("**Status.")][0])


def provider_run():
    with open(FEED_COPY, "rb") as handle:
        body = handle.read()
    with mock.patch.object(own, "fetch_feed", return_value=(body, "https://oneclient.sfx.ms/Win/Prod/copy_1.xml")):
        return _win_support.run_processor(own.OneDriveInfoProvider, {})


class RecipeFileTests(unittest.TestCase):
    def test_the_three_files_are_valid_property_lists(self):
        for path in (DOWNLOAD, CIMIAN, PCMAN):
            with self.subTest(path=os.path.basename(path)):
                if os.path.exists("/usr/bin/plutil"):
                    result = subprocess.run(["plutil", "-lint", path], capture_output=True, text=True)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                recipe = load(path)
                for key in ("Description", "Identifier", "Input", "MinimumVersion", "Process"):
                    self.assertIn(key, recipe)
                self.assertEqual(recipe["MinimumVersion"], "1.0.0")

    def test_identifiers_and_parents(self):
        download, cimian, pcman = load(DOWNLOAD), load(CIMIAN), load(PCMAN)
        self.assertEqual(download["Identifier"], IDENTIFIER_PREFIX + ".download.OneDrive-Win")
        self.assertEqual(cimian["Identifier"], IDENTIFIER_PREFIX + ".cimian.OneDrive")
        self.assertEqual(pcman["Identifier"], IDENTIFIER_PREFIX + ".pcman.OneDrive")
        self.assertEqual(cimian["ParentRecipe"], download["Identifier"])
        self.assertEqual(pcman["ParentRecipe"], download["Identifier"])
        self.assertNotIn("ParentRecipe", download)

    def test_the_download_steps_in_order(self):
        steps = [step["Processor"] for step in load(DOWNLOAD)["Process"]]
        self.assertEqual(steps, [OWN_PROCESSOR, "URLDownloader", "EndOfCheckPhase", SHARED_PREFIX + "ChecksumVerifier",
                                 SHARED_PREFIX + "AuthenticodeVerifier", SHARED_PREFIX + "WindowsExeVersion"])

    def test_the_provider_takes_no_arguments_and_the_recipe_has_no_input_but_name(self):
        recipe = load(DOWNLOAD)
        self.assertNotIn("Arguments", recipe["Process"][0])
        self.assertEqual(recipe["Input"], {"NAME": "OneDrive"})
        self.assertEqual(own.OneDriveInfoProvider.input_variables, {})

    def test_the_downloader_gets_its_address_from_the_provider_and_keeps_its_name(self):
        step = load(DOWNLOAD)["Process"][1]
        self.assertEqual(step["Processor"], "URLDownloader")
        self.assertNotIn("Arguments", step)
        self.assertIn("url", own.OneDriveInfoProvider.output_variables)

    def test_the_hash_step_checks_the_feeds_hash(self):
        step = step_of(load(DOWNLOAD), "/ChecksumVerifier")
        self.assertEqual(step["Arguments"], {"pathname": "%pathname%", "expected_sha256": "%expected_sha256%"})
        self.assertIn("expected_sha256", own.OneDriveInfoProvider.output_variables)

    def test_the_label_is_the_signed_files_own_and_the_feeds_version_must_equal_it(self):
        recipe = load(DOWNLOAD)
        names = [step["Processor"] for step in recipe["Process"]]
        self.assertGreater(names.index(SHARED_PREFIX + "WindowsExeVersion"), names.index(SHARED_PREFIX + "AuthenticodeVerifier"))
        self.assertEqual(step_of(recipe, "/WindowsExeVersion")["Arguments"], {
            "pathname": "%pathname%", "expected_product_name": "Microsoft OneDrive",
            "expected_company_name": "Microsoft Corporation", "expected_version": "%version%"})
        self.assertNotIn("set_version", read(DOWNLOAD))

    def test_the_label_is_passed_by_both_importer_recipes(self):
        self.assertEqual(load(PCMAN)["Process"][0]["Arguments"]["pcman_version"], "%version%")
        self.assertEqual(load(CIMIAN)["Process"][0]["Arguments"]["version"], "%version%")
        self.assertNotIn("pcman_version", read(DOWNLOAD))

    def test_every_variable_a_recipe_uses_is_an_input_or_set_by_an_earlier_step(self):
        for path in (DOWNLOAD, CIMIAN, PCMAN):
            recipe = load(path)
            known = set(recipe["Input"]) | SET_BY_CORE_STEPS
            if path != DOWNLOAD:
                known |= set(load(DOWNLOAD)["Input"]) | set(own.OneDriveInfoProvider.output_variables)
            for step in recipe["Process"]:
                for value in step.get("Arguments", {}).values():
                    for name in re.findall(r"%([A-Za-z_]+)%", str(value)):
                        with self.subTest(recipe=os.path.basename(path), variable=name):
                            self.assertIn(name, known)
                known |= set(step.get("Arguments", {}))
                if step["Processor"] == OWN_PROCESSOR:
                    known |= set(own.OneDriveInfoProvider.output_variables)

    def test_the_inputs_of_the_importer_recipes(self):
        pcman, cimian = load(PCMAN), load(CIMIAN)
        self.assertEqual(pcman["Input"], {"NAME": "OneDrive", "PCMAN_TEMPLATE": "onedrive"})
        self.assertEqual(pcman["Process"][0]["Arguments"], {
            "pathname": "%pathname%", "pcman_template": "%PCMAN_TEMPLATE%", "pcman_version": "%version%"})
        self.assertEqual(sorted(cimian["Input"]), ["CIMIAN_NAME", "CIMIAN_SUBDIRECTORY", "NAME", "pkginfo"])
        self.assertEqual(cimian["Input"]["CIMIAN_NAME"], pcman["Input"]["PCMAN_TEMPLATE"])
        self.assertEqual(cimian["Input"]["CIMIAN_SUBDIRECTORY"], "")
        self.assertEqual(cimian["Input"]["pkginfo"], {"display_name": "Microsoft OneDrive", "developer": "Microsoft"})
        self.assertEqual(cimian["Process"][0]["Arguments"], {
            "pathname": "%pathname%", "cimian_name": "%CIMIAN_NAME%",
            "cimian_subdirectory": "%CIMIAN_SUBDIRECTORY%", "version": "%version%"})

    def test_no_file_name_of_ours_is_the_name_of_a_recipe_in_another_repository(self):
        ours = [os.path.basename(path)[: -len(".recipe")].casefold() for path in (DOWNLOAD, CIMIAN, PCMAN)]
        for name in ours:
            self.assertNotIn(name, [other.casefold() for other in NAMES_OF_OTHER_REPOSITORIES])

    def test_no_stop_on_an_unchanged_download_no_latest_only_no_blocking_applications(self):
        for path in (DOWNLOAD, CIMIAN, PCMAN):
            text = read(path)
            for word in ("StopProcessingIf", "latest_only", "blocking_applications"):
                self.assertNotIn(word, text)

    def test_nothing_of_the_build_machine_is_in_a_recipe(self):
        for path in (DOWNLOAD, CIMIAN, PCMAN):
            text = read(path)
            for name in NEVER_IN_A_RECIPE + ("catalogs", "catalog", "pcman_catalogs", "path", "repo", "directory",
                                             "cimian_repo", "cimian_dry_run", "cimian_allow_unverified", "CIMIAN_REPO"):
                self.assertNotIn("<key>%s</key>" % name, text)

    def test_no_value_of_a_recipe_is_a_path_or_a_catalog(self):
        for path in (DOWNLOAD, CIMIAN, PCMAN):
            recipe = load(path)
            values = [value for value in recipe["Input"].values() if isinstance(value, str)]
            for step in recipe["Process"]:
                values.extend(value for value in step.get("Arguments", {}).values() if isinstance(value, str))
            for value in values:
                with self.subTest(path=os.path.basename(path), value=value):
                    self.assertFalse(value.startswith(("/", "~", ".")), value)
                    self.assertNotIn("\\", value)
                    self.assertNotIn("Production", value)
                    self.assertNotIn("Testing", value)

    def test_no_recipe_gives_switches(self):
        for path in (DOWNLOAD, CIMIAN, PCMAN):
            text = read(path)
            for word in ("/allusers", "/silent", "<key>args</key>", "<key>installer</key>"):
                self.assertNotIn(word, text)

    def test_every_description_says_that_it_was_not_run(self):
        for path in (DOWNLOAD, CIMIAN, PCMAN):
            text = flat(load(path)["Description"])
            with self.subTest(path=os.path.basename(path)):
                self.assertIn("NOT run under AutoPkg", text)
                self.assertNotRegex(text, r"(?i)\brehearsed\b")

    def test_the_download_description_says_what_a_reader_must_know(self):
        text = flat(load(DOWNLOAD)["Description"])
        for needle in ("verified twice", "OneDriveInfoProvider", own.FEED_URL, "one redirect to oneclient.sfx.ms",
                       "no entity is expanded", "throttle 100 (never a staged one)", "amd64binary",
                       "https://oneclient.sfx.ms/Win/Installers/(the version)/amd64/OneDriveSetup.exe",
                       "ChecksumVerifier", "AuthenticodeVerifier",
                       "CN and O Microsoft Corporation, L Redmond, ST Washington, C US, and no OU", ROOT,
                       "ProductName must be Microsoft OneDrive", "must equal the feed's currentversion",
                       "the feed's own XML signature is not verified", "root issues for all of Microsoft's products",
                       "not the intermediate's", "needs osslsigncode", "read on 2026-12-11"):
            self.assertIn(needle, text)

    def test_the_importer_descriptions(self):
        for path, flag, word in ((CIMIAN, "cimian_allow_unverified", "cimian_dry_run"),
                                 (PCMAN, "pcman_allow_unverified", "pcman_dry_run")):
            text = flat(load(path)["Description"])
            with self.subTest(path=os.path.basename(path)):
                self.assertTrue(text.startswith("This import is verified by the steps of the download recipe"))
                for needle in (flag, word, "published, NOT verified", "WindowsExeVersion", "26.213.1101.0009",
                               "the client reads 0009 and 9 as the same number", "NOT established"):
                    self.assertIn(needle, text)
        self.assertNotIn("upgrade code", load(PCMAN)["Description"])
        self.assertNotIn("pcman", read(CIMIAN).lower())
        self.assertNotIn("package tool", read(CIMIAN).lower())


class SignatureTests(unittest.TestCase):
    def test_the_step_checks_the_downloaded_file_with_microsofts_name_and_the_pinned_root(self):
        import AuthenticodeVerifier
        arguments = step_of(load(DOWNLOAD), "/AuthenticodeVerifier")["Arguments"]
        self.assertEqual(arguments["pathname"], "%pathname%")
        self.assertEqual(arguments["expected_signer"], SIGNER)
        self.assertEqual(arguments["code_signing_roots"], [ROOT])
        self.assertEqual(arguments["timestamp_roots"], [ROOT])
        self.assertIn(ROOT, AuthenticodeVerifier.PINNED_ROOTS)
        self.assertNotIn("digest_algorithms", arguments)

    def test_both_checks_come_right_after_the_check_phase_and_before_the_version_step(self):
        names = [step["Processor"] for step in load(DOWNLOAD)["Process"]]
        end = names.index("EndOfCheckPhase")
        self.assertEqual(names[end + 1], SHARED_PREFIX + "ChecksumVerifier")
        self.assertEqual(names[end + 2], SHARED_PREFIX + "AuthenticodeVerifier")
        self.assertEqual(names[-1], SHARED_PREFIX + "WindowsExeVersion")

    def test_both_pairs_are_what_both_importers_accept(self):
        import AuthenticodeVerifier
        import ChecksumVerifier
        import CimianImporter
        import PcmanImporter
        for module in (CimianImporter, PcmanImporter):
            self.assertIn(module.SIGNATURE_FLAG_VARIABLE, AuthenticodeVerifier.AuthenticodeVerifier.output_variables)
            self.assertIn(module.SIGNATURE_HASH_VARIABLE, AuthenticodeVerifier.AuthenticodeVerifier.output_variables)
        self.assertIn("checksum_verified", ChecksumVerifier.ChecksumVerifier.output_variables)
        self.assertIn("checksum_sha256", ChecksumVerifier.ChecksumVerifier.output_variables)

    def test_no_recipe_sets_the_allowance_or_a_verified_flag_itself(self):
        for path in (DOWNLOAD, CIMIAN, PCMAN):
            text = read(path)
            for word in ("<key>pcman_allow_unverified</key>", "<key>cimian_allow_unverified</key>",
                         "<key>checksum_verified</key>", "<key>signature_verified</key>",
                         "<key>signature_sha256</key>", "<key>checksum_sha256</key>"):
                self.assertNotIn(word, text)


class ProcessorTests(unittest.TestCase):
    def test_every_named_processor_exists(self):
        for path in (DOWNLOAD, CIMIAN, PCMAN):
            for step in load(path)["Process"]:
                name = step["Processor"]
                if name.startswith(SHARED_PREFIX):
                    self.assertTrue(os.path.isfile(os.path.join(SHARED_DIR, name[len(SHARED_PREFIX):] + ".py")), name)
                elif name.startswith(PCMAN_PREFIX):
                    self.assertTrue(os.path.isfile(os.path.join(PCMAN_DIR, name[len(PCMAN_PREFIX):] + ".py")), name)
                elif name not in CORE_PROCESSORS:
                    self.assertTrue(os.path.isfile(os.path.join(RECIPE_DIR, name + ".py")), name)

    def test_the_own_processor_has_no_prefix_and_a_class_of_the_same_name(self):
        self.assertIn("class %s(Processor):" % OWN_PROCESSOR, read(PROVIDER_FILE))
        self.assertEqual(load(DOWNLOAD)["Process"][0]["Processor"], OWN_PROCESSOR)

    def test_the_stub_identifier_is_the_prefix_of_the_processor_names(self):
        stub = load(os.path.join(SHARED_DIR, "SharedProcessors.recipe"))
        self.assertEqual(stub["Identifier"] + "/", SHARED_PREFIX)

    def test_every_argument_is_a_declared_input(self):
        classes = processor_classes()
        for path in (DOWNLOAD, CIMIAN, PCMAN):
            for name, args in named_steps(load(path)):
                for key in args:
                    with self.subTest(recipe=os.path.basename(path), processor=name, argument=key):
                        self.assertIn(key, classes[name].input_variables)

    def test_every_required_input_is_passed_or_comes_from_the_machine(self):
        classes = processor_classes()
        for path in (DOWNLOAD, CIMIAN, PCMAN):
            for name, args in named_steps(load(path)):
                for key, flags in classes[name].input_variables.items():
                    if not flags.get("required") or "default" in flags:
                        continue
                    with self.subTest(recipe=os.path.basename(path), processor=name, input=key):
                        if key in SUPPLIED_BY_THE_MACHINE.get(name, ()):
                            self.assertNotIn(key, args)
                        else:
                            self.assertIn(key, args)


class HygieneTests(unittest.TestCase):
    def files(self):
        for folder, dirs, files in os.walk(RECIPE_DIR):
            dirs[:] = [d for d in dirs if d != "__pycache__"]
            for name in files:
                if not name.endswith(".pyc"):
                    yield os.path.join(folder, name)

    def test_no_file_holds_a_value_that_belongs_to_one_site(self):
        for path in self.files():
            text = read(path)
            for kind, pattern in shared_hygiene.FORBIDDEN_PATTERNS.items():
                with self.subTest(file=os.path.relpath(path, RECIPE_DIR), kind=kind):
                    self.assertIsNone(pattern.search(text))

    def test_nothing_deeper_than_the_tests_folder(self):
        for path in self.files():
            self.assertLessEqual(len(os.path.relpath(path, RECIPE_DIR).split(os.sep)), 2, path)

    def test_the_folder_holds_only_what_is_expected(self):
        names = sorted(os.path.relpath(path, RECIPE_DIR) for path in self.files())
        self.assertEqual(names, sorted([
            "OneDrive-Win.download.recipe", "OneDrive.cimian.recipe", "OneDrive.pcman.recipe", "OneDriveInfoProvider.py",
            "README.md", os.path.join("tests", "__init__.py"), os.path.join("tests", "test_recipes.py"),
            os.path.join("tests", "test_info_provider.py"), os.path.join("tests", "feed.xml"),
        ]))

    def test_no_file_holds_a_hash_in_hex(self):
        for path in self.files():
            with self.subTest(path=os.path.relpath(path, RECIPE_DIR)):
                self.assertIsNone(HEX_64.search(read(path)))


class ReadmeTests(unittest.TestCase):
    def setUp(self):
        self.raw = read(README)
        self.text = flat(self.raw)
        self.generic = self.raw[self.raw.index("## With any Cimian repository"):self.raw.index("## With the package tool (pcman)")]
        self.tool = self.raw[self.raw.index("## With the package tool (pcman)"):self.raw.index("\n## Other facts")]

    @staticmethod
    def commands(text, name):
        return [line.strip() for line in text.splitlines() if re.match(r"^\s*autopkg %s\b" % name, line)]

    def test_the_readme_opens_with_a_bold_status_line(self):
        lines = [line for line in self.raw.splitlines() if line.strip()]
        self.assertEqual(lines[0], "# Win-OneDrive")
        self.assertTrue(lines[1].startswith("A Windows recipe pair"))
        self.assertTrue(lines[2].startswith("**Status. NOT run under AutoPkg"))
        self.assertTrue(lines[2].endswith("**"))
        verified, _, not_established = status_line().partition("NOT established:")
        for needle in ("Read on 2026-12-11", own.FEED_URL, "answered `302`", "33342 bytes", "149628264 bytes",
                       "its SHA-256 was the feed's", "outside `autopkg run`", "a copy with one byte changed was refused"):
            self.assertIn(needle, verified)
        for needle in ("a run under `autopkg run`", "`/allusers /silent`", "as SYSTEM", "any install check",
                       "any install on a PC", "STOP: nothing was written", "Never accept new trust information first"):
            self.assertIn(needle, not_established)

    def test_every_make_override_command_names_an_override_folder(self):
        commands = list(re.finditer(r"autopkg make-override([^`\n]*)", self.raw))
        self.assertEqual(len(commands), 2)
        for match in commands:
            self.assertIn("--override-dir=", match.group(1))

    def test_every_run_and_every_trust_command_carries_the_override_dir_and_the_path(self):
        pattern = re.compile(r"^[ \t]*(autopkg (?:run|verify-trust-info|update-trust-info)\b.*)$", re.M)
        commands = [match.group(1) for match in pattern.finditer(self.raw)]
        self.assertEqual(len([c for c in commands if c.startswith("autopkg run")]), 6)
        self.assertEqual(len([c for c in commands if c.startswith("autopkg verify-trust-info")]), 4)
        self.assertEqual(len([c for c in commands if c.startswith("autopkg update-trust-info")]), 2)
        for command in commands:
            with self.subTest(command=command):
                self.assertRegex(command, r"^autopkg (run|verify-trust-info|update-trust-info)( -vv?)? "
                                          r"--override-dir=<the Windows overrides folder> "
                                          r"<the Windows overrides folder>/OneDrive\.(?:cimian|pcman)\.recipe$")
                self.assertNotIn("com.github.", command)

    def test_no_prose_line_shows_a_full_command_without_the_option(self):
        for match in re.finditer(r"`(autopkg (?:run|verify-trust-info|update-trust-info)[^`]*<[^`]*)`", self.raw):
            self.assertIn("--override-dir=", match.group(1))

    def test_every_command_of_each_way_names_its_own_recipe(self):
        for text, recipe, other in ((self.generic, "OneDrive.cimian", "OneDrive.pcman"),
                                    (self.tool, "OneDrive.pcman", "OneDrive.cimian")):
            for name in ("run", "verify-trust-info", "update-trust-info", "make-override"):
                for command in self.commands(text, name):
                    with self.subTest(command=command):
                        self.assertIn(recipe, command)
                        self.assertNotIn(other, command)
            self.assertEqual(len(self.commands(text, "run")), 3)
            self.assertEqual(len(self.commands(text, "make-override")), 1)
            self.assertEqual(len(self.commands(text, "repo-add")), 1)

    def test_the_sections_come_in_order(self):
        positions = [self.raw.index(mark) for mark in (
            "**Status.", "| Recipe |", "## How the feed is read", "## What protects, and what does not",
            "## The label is the signed file's version, and the feed's version must equal it",
            "## Run every override with `--override-dir`", "## With any Cimian repository",
            "### 1. What must exist first", "### 2. Make the override INTO THE WINDOWS OVERRIDES FOLDER",
            "### 3. First try: a dry run", "### 4. Switch a real run on", "### 5. The real run, the catalogs, the second run",
            "### 6. When a recipe or a processor changes upstream", "### A share that is not mounted",
            "## With the package tool (pcman)", "## a. What must exist first",
            "## b. Make the override INTO THE WINDOWS OVERRIDES FOLDER", "## c. First try: a dry run",
            "## d. Switch a real run on", "## e. The real run, the catalogs, the second run",
            "## f. When a recipe or a processor changes upstream", "## g. A share that is not mounted",
            "## Other facts", "## Tests")]
        self.assertEqual(positions, sorted(positions))

    def test_the_table_has_the_three_recipes(self):
        for name, identifier, word in (
                ("OneDrive-Win.download.recipe", "com.github.serrc-techops.download.OneDrive-Win", "OneDriveInfoProvider"),
                ("OneDrive.cimian.recipe", "com.github.serrc-techops.cimian.OneDrive", "CimianImporter"),
                ("OneDrive.pcman.recipe", "com.github.serrc-techops.pcman.OneDrive", "pcman")):
            rows = [line for line in self.raw.splitlines() if line.startswith("| `%s` | `%s` |" % (name, identifier))]
            self.assertEqual(len(rows), 1, name)
            self.assertIn(word, rows[0])

    def test_the_parent_recipe_check_names_the_recipe_the_override_was_made_from(self):
        self.assertIn("`ParentRecipe`: it must be `com.github.serrc-techops.cimian.OneDrive`**", flat(self.generic))
        self.assertIn("`ParentRecipe`: it must be `com.github.serrc-techops.pcman.OneDrive`**", flat(self.tool))
        self.assertIn("autopkg list-recipes | grep -i OneDrive-Win", self.generic)
        self.assertIn("autopkg list-recipes | grep -i OneDrive.pcman", self.tool)

    def test_the_generic_way_names_nothing_of_the_package_tool_to_run(self):
        for word in ("pcman import", "pcman catalogs", "pcman versions", "pcman_root", "pcman_python",
                     "PCMAN_TEMPLATE", "PcmanImporter"):
            self.assertNotIn(word, self.generic)
        self.assertIn("no package tool", self.generic)
        for needle in ("defaults write com.github.autopkg CIMIAN_REPO -string", "Add :Input:cimian_dry_run bool false",
                       "Cimian's `makecatalogs`", "What a person completes by hand for an `.exe`",
                       "StatusService.cs:194-219", "does NOT give the silent arguments"):
            self.assertIn(needle, self.generic)

    def test_the_lines_that_the_generic_way_quotes_are_in_the_processor(self):
        source = read(os.path.join(SHARED_DIR, "CimianImporter.py"))
        for fragment in ("WARNING: DRY RUN. Nothing was written, because cimian_dry_run is on.", "Would write ",
                         "No template: the pkginfo is built from the inputs.", "Nothing new: ", "Published ",
                         "Build the catalogs with makecatalogs.", "Is the share mounted?"):
            self.assertIn(fragment, source)
            self.assertIn(fragment.strip(), self.generic.replace("`", ""))
        self.assertIn("WARNING: DRY RUN. Nothing was written, because pcman_dry_run is on.",
                      read(os.path.join(PCMAN_DIR, "PcmanImporter.py")).replace('"\n                "', ""))

    def test_the_lines_that_the_readme_quotes_are_the_providers(self):
        _, messages = provider_run()
        section = self.raw[self.raw.index("## How the feed is read"):self.raw.index("## What protects")]
        self.assertEqual(len(messages), 4)
        for message, shown in zip(messages, [line.strip() for line in section.splitlines() if line.startswith("    ")]):
            prefix = re.split(r"<|https://oneclient\.sfx\.ms/Win/Prod/", shown)[0]
            with self.subTest(message=message):
                self.assertTrue(message.startswith(prefix), (message, prefix))
        self.assertIn("Not used: 2 staged update element(s) with throttle 50, 1.", section)

    def test_the_readme_says_how_the_feed_is_read(self):
        for needle in ("accepts exactly one, only to `https` on `oneclient.sfx.ms`", "No entity is expanded.",
                       "exactly one `update` with `throttle=\"100\"`", "never a staged one",
                       "`https://oneclient.sfx.ms/Win/Installers/<currentversion>/amd64/OneDriveSetup.exe`",
                       "base64 of exactly 32 bytes"):
            self.assertIn(needle, self.text)

    def test_the_readme_says_what_protects_and_what_not(self):
        for needle in ("**The download is verified twice.**", "`CN=Microsoft Corporation`", "`O=Microsoft Corporation`",
                       "`L=Redmond`", "`ST=Washington`", "`C=US`", "and no `OU`", "`%s`" % ROOT,
                       "Microsoft Windows Code Signing PCA 2024", "Microsoft Time-Stamp PCA 2010",
                       "**The feed and the file come from the same vendor**", "XML signature is NOT verified",
                       "a bad release that Microsoft itself signed passes", "only the signing certificate's CRL is read",
                       "**The root issues for all of Microsoft's products.**", "**An older release, signed for real**",
                       "the step stops the run until a person has looked and changed the recipe",
                       "**The step needs `osslsigncode`**",
                       "**Every override that uses the signature step needs its trust renewed**"):
            self.assertIn(needle, self.text)

    def test_the_label_section(self):
        start = self.text.index("## The label is the signed file's version")
        section = self.text[start:self.text.index("## Run every override")]
        for needle in ("`expected_version`", "On 2026-12-11 both were `26.213.1101.0009`", "`26.213.1101.9`",
                       "**The leading zeros stay in the label.**", "NOT established", "Neither importer has run with it."):
            self.assertIn(needle, section)

    def test_the_first_import_is_an_exe_with_a_version_and_the_chocolatey_switches(self):
        command = flat(re.search(r"pcman import ([^`]*?--build)", self.raw, re.S).group(1))
        for needle in ("--name onedrive", "--version <the label that the first dry run prints>",
                       "--install-arguments '/allusers /silent'", "--architectures x64",
                       '--display-name "Microsoft OneDrive"', "--developer Microsoft", "--no-prompt"):
            self.assertIn(needle, command)
        self.assertNotIn("--install-path", command)
        step = flat(self.raw[self.raw.index("3. **The template item"):self.raw.index("## b.")])
        for needle in ("as a proposal that was NOT run", "the item's kind is `exe`", "community Chocolatey package's",
                       "**NOT tested on a PC as SYSTEM.**", "`/silent` is not on that page"):
            self.assertIn(needle, step)
        first_imports = list(re.finditer(r"pcman import [^`]*?--name", self.raw))
        self.assertEqual(len(first_imports), 1)

    def test_the_hand_command_uses_the_template_and_a_label(self):
        match = re.search(r"\n    (pcman import <the file> --template onedrive[^\n]*)\n", self.raw)
        self.assertTrue(match)
        self.assertIn("--version <the label>", match.group(1))
        self.assertIn("It uses the template, so it makes no second item", self.text)

    def test_nothing_in_the_readme_claims_a_run_that_did_not_happen(self):
        self.assertNotRegex(self.text, r"(?i)\bwas rehearsed\b")
        self.assertNotIn("in the form that ran on", self.text)
        self.assertNotIn("was tested on a PC", self.text)
        self.assertGreaterEqual(self.text.count("(not run)"), 4)


class ChainTests(_pcman_support.ToolTestCase):
    """The chain with the real processors and the stand-in package tool: the provider (on the feed
    copy), a file that stands for the download, and the importer with the pcman recipe's arguments."""

    def steps_run(self, verified=True):
        processor, _ = provider_run()
        env = {k: processor.env[k] for k in own.OneDriveInfoProvider.output_variables}
        path = os.path.join(self.downloads, env["url"].rsplit("/", 1)[-1])
        with open(path, "wb") as handle:
            handle.write(b"MZ stands for the installer")
        env["pathname"] = path
        if verified:
            digest = _win_support.sha256_hex(path)
            env.update(checksum_verified=True, checksum_sha256=digest, signature_verified=True, signature_sha256=digest)
        return env

    def importer_env(self, env, **extra):
        values = {"%pathname%": env["pathname"], "%PCMAN_TEMPLATE%": load(PCMAN)["Input"]["PCMAN_TEMPLATE"],
                  "%version%": env["version"]}
        result = dict(env)
        result.update({"pcman_root": self.root, "pcman_path": self.msi_bin})
        for name, value in load(PCMAN)["Process"][0]["Arguments"].items():
            result[name] = values.get(value, value)
        result.update(extra)
        return result

    def test_the_label_keeps_its_leading_zeros_and_reaches_the_tool(self):
        self.behave(result=_pcman_support.result_file_content(result="dry-run", name="onedrive", version=LABEL))
        env = self.steps_run()
        self.assertEqual(env["version"], LABEL)
        self.assertEqual(os.path.basename(env["pathname"]), "OneDriveSetup.exe")
        processor, _ = _win_support.run_processor(_pcman_support.importer.PcmanImporter, self.importer_env(env))
        argv = self.record()["argv"]
        self.assertEqual(argv[argv.index("--version") + 1], LABEL)
        self.assertEqual(argv[argv.index("--template") + 1], "onedrive")
        self.assertIn("--dry-run", argv)
        self.assertEqual(processor.env["pcman_importer_summary_result"]["data"]["result"], "dry run, nothing written")

    def test_a_real_run_with_both_checks_publishes_as_verified(self):
        self.behave(result=_pcman_support.result_file_content(name="onedrive", version=LABEL))
        run = self.importer_env(self.steps_run(), pcman_dry_run=False)
        processor, _ = _win_support.run_processor(_pcman_support.importer.PcmanImporter, run)
        self.assertEqual(processor.env["pcman_importer_summary_result"]["data"]["result"], "published")

    def test_a_real_run_without_the_checks_is_refused_before_the_tool_starts(self):
        run = self.importer_env(self.steps_run(verified=False), pcman_dry_run=False)
        with self.assertRaises(_win_support.ProcessorError) as caught:
            _win_support.run_processor(_pcman_support.importer.PcmanImporter, run)
        self.assertIn("The download was not verified", str(caught.exception))
        self.assertFalse(self.was_run(), "the tool must not start")


class CimianChainTests(_win_support.RepoTestCase):
    """The chain with the real CimianImporter and a temporary repository."""

    def run_chain(self, verified=True, **extra):
        recipe = load(CIMIAN)
        run = {"pathname": self.exe, "version": LABEL}
        if verified:
            digest = _win_support.sha256_hex(self.exe)
            run.update(checksum_verified=True, checksum_sha256=digest, signature_verified=True, signature_sha256=digest)
        run.update(recipe["Input"])
        run["CIMIAN_NAME"] = "Example-Chain"
        arguments = {}
        for name, value in recipe["Process"][0]["Arguments"].items():
            for variable in re.findall(r"%([A-Za-z_]+)%", value):
                value = value.replace("%" + variable + "%", str(run[variable]))
            arguments[name] = value
        env = dict(run)
        env.update({"cimian_repo": self.repo, "cimian_dry_run": False, "cimian_path": self.msi_bin})
        env.update(arguments)
        env.update(extra)
        return _win_support.run_processor(_win_support.cimian.CimianImporter, env)

    @_win_support.needs_yaml
    def test_the_chain_with_both_checks_publishes_the_label_with_its_leading_zeros(self):
        processor, messages = self.run_chain()
        self.assertEqual(processor.env["cimian_importer_summary_result"]["data"]["result"], "published")
        self.assertFalse([m for m in messages if "NOT verified" in m or "WITHOUT a verified" in m])
        self.assertEqual(processor.env["cimian_version_imported"], LABEL)
        new = self.read_pkginfo("Example-Chain-%s.yaml" % LABEL)
        self.assertEqual(new["version"], LABEL)
        self.assertEqual(new["display_name"], "Microsoft OneDrive")
        self.assertEqual(new["developer"], "Microsoft")
        self.assertEqual(new["installer"]["type"], "exe")
        self.assertNotIn("args", new["installer"])

    @_win_support.needs_yaml
    def test_the_chain_without_the_checks_is_refused(self):
        with self.assertRaises(_win_support.ProcessorError) as caught:
            self.run_chain(verified=False)
        self.assertIn("The download was not verified", str(caught.exception))

    @_win_support.needs_yaml
    def test_a_second_run_with_the_same_file_has_nothing_new(self):
        self.run_chain()
        before = self.repo_tree()
        processor, _ = self.run_chain()
        self.assertEqual(processor.env["cimian_result"], "nothing-new")
        self.assertEqual(self.repo_tree(), before)


if __name__ == "__main__":
    unittest.main()
