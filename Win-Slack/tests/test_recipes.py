"""Tests of the three Slack recipes. Nothing here runs AutoPkg or uses the network.

The recipes are read as property lists. Each step that names one of our shared
processors is compared with what that processor declares (see
../../Win-SharedProcessors). The shared folder's tests are run separately.

The pair was rebuilt on 2026-12-11 for Slack's MSIX. Its download is verified by
Authenticode signature (the step was added that day and has not run under AutoPkg).
The tests pin what the signer and the roots are, that no recipe sets a verified flag
or an allowance, and that the README and the Descriptions say what was and was not
established.
"""
import os
import plistlib
import re
import sys
import unittest

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
RECIPE_DIR = os.path.dirname(TESTS_DIR)
SHARED_DIR = os.path.join(os.path.dirname(RECIPE_DIR), "Win-SharedProcessors")
SHARED_TESTS_DIR = os.path.join(SHARED_DIR, "tests")
PCMAN_DIR = os.path.join(os.path.dirname(RECIPE_DIR), "Win-PcmanProcessors")
PCMAN_TESTS_DIR = os.path.join(PCMAN_DIR, "tests")
for _path in (SHARED_TESTS_DIR, PCMAN_TESTS_DIR):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import _win_support  # noqa: E402,F401  (installs the autopkglib stand-in, imports the processors)
import _pcman_support  # noqa: E402,F401  (the stand-in for the package tool, and its processor)
import test_public_repository as shared_hygiene  # noqa: E402

IDENTIFIER_PREFIX = "com.github.serrc-techops"
SHARED_PREFIX = IDENTIFIER_PREFIX + ".SharedProcessors/"
PCMAN_PREFIX = IDENTIFIER_PREFIX + ".PcmanProcessors/"
DOWNLOAD = os.path.join(RECIPE_DIR, "Slack-Win.download.recipe")
CIMIAN = os.path.join(RECIPE_DIR, "Slack.cimian.recipe")
PCMAN = os.path.join(RECIPE_DIR, "Slack.pcman.recipe")
README = os.path.join(RECIPE_DIR, "README.md")
SIGNER = {"CN": "Slack Technologies, LLC", "O": "Slack Technologies, LLC", "L": "San Francisco",
          "ST": "California", "C": "US"}
ROOT = "digicert-trusted-root-g4"
IDENTITY_NAME = "com.tinyspeck.slackdesktop"
# Required inputs that a recipe must NOT pass: they come from AutoPkg's preferences or the override.
SUPPLIED_BY_THE_MACHINE = {"PcmanImporter": {"pcman_root"}}
NEVER_IN_A_RECIPE = ("pcman_root", "pcman_dry_run", "pcman_python", "pcman_path", "pcman_cimian_repo",
                     "pcman_config", "pcman_cimian_catalogs", "pcman_state_dir", "pcman_allow_unverified",
                     "cimian_allow_unverified", "cimian_dry_run", "cimian_repo", "signature_verified",
                     "signature_sha256", "checksum_verified", "pcman_version", "cimian_pkginfo_wins")
# The one sentence that the README, and each Description, must carry.
SIGNATURE_SENTENCE = ("The signature step for a package was added on 2026-12-11 and the recipe has not run "
                      "under AutoPkg yet")


def load(path):
    with open(path, "rb") as handle:
        return plistlib.load(handle)


def read(path):
    with open(path, "r", encoding="utf-8") as handle:
        return handle.read()


def processor_classes():
    import importlib
    classes = {}
    for name in ("PcmanImporter", "CimianImporter", "AuthenticodeVerifier"):
        classes[name] = getattr(importlib.import_module(name), name)
    return classes


def shared_steps(recipe):
    """The steps that name a processor of this repository, of either folder: (name, arguments)."""
    for step in recipe["Process"]:
        for prefix in (SHARED_PREFIX, PCMAN_PREFIX):
            if step["Processor"].startswith(prefix):
                yield step["Processor"][len(prefix):], step.get("Arguments", {})


class RecipeFileTests(unittest.TestCase):
    def test_the_three_files_are_property_lists_with_the_keys_that_autopkg_reads(self):
        for path in (DOWNLOAD, CIMIAN, PCMAN):
            with self.subTest(path=os.path.basename(path)):
                recipe = load(path)
                for key in ("Description", "Identifier", "Input", "MinimumVersion", "Process"):
                    self.assertIn(key, recipe)

    def test_identifiers_and_parents(self):
        parent = IDENTIFIER_PREFIX + ".download.Slack-Win"
        self.assertEqual(load(DOWNLOAD)["Identifier"], parent)
        self.assertNotIn("ParentRecipe", load(DOWNLOAD))
        self.assertEqual(load(CIMIAN)["Identifier"], IDENTIFIER_PREFIX + ".cimian.Slack")
        self.assertEqual(load(PCMAN)["Identifier"], IDENTIFIER_PREFIX + ".pcman.Slack")
        self.assertEqual(load(CIMIAN)["ParentRecipe"], parent)
        self.assertEqual(load(PCMAN)["ParentRecipe"], parent)

    def test_the_download_steps_in_order(self):
        steps = [step["Processor"] for step in load(DOWNLOAD)["Process"]]
        self.assertEqual(steps, ["URLDownloader", "EndOfCheckPhase", SHARED_PREFIX + "AuthenticodeVerifier"])

    def test_the_downloader_uses_the_redirecting_address_with_a_fixed_file_name(self):
        recipe = load(DOWNLOAD)
        args = recipe["Process"][0]["Arguments"]
        self.assertEqual(args, {"url": "%DOWNLOAD_URL%", "filename": "%DOWNLOAD_FILENAME%"})
        self.assertEqual(recipe["Input"]["DOWNLOAD_URL"],
                         "https://slack.com/api/desktop.latestRelease?arch=x64&variant=msix&redirect=true")
        self.assertEqual(recipe["Input"]["DOWNLOAD_FILENAME"], "Slack.msix")
        self.assertTrue(recipe["Input"]["DOWNLOAD_URL"].startswith("https://"))
        self.assertNotIn("msi&", recipe["Input"]["DOWNLOAD_URL"].replace("msix&", ""))

    def test_no_step_of_the_old_msi_chain_is_left(self):
        text = read(DOWNLOAD) + read(CIMIAN) + read(PCMAN)
        for old in ("URLTextSearcher", "RELEASE_NOTES_URL", "VERSION_PATTERN", "slack-standalone", "curl_opts",
                    "msiinfo"):
            self.assertNotIn(old, text)

    def test_the_verifier_takes_the_downloaded_file_the_exact_signer_and_the_pinned_roots(self):
        step = load(DOWNLOAD)["Process"][2]
        self.assertEqual(step["Arguments"], {
            "pathname": "%pathname%",
            "expected_signer": SIGNER,
            "code_signing_roots": [ROOT],
            "timestamp_roots": [ROOT],
        })
        self.assertNotIn("OU", step["Arguments"]["expected_signer"])
        self.assertNotIn("digest_algorithms", step["Arguments"])

    def test_the_importers_have_one_step_each_and_no_version_label(self):
        for path, name in ((CIMIAN, "CimianImporter"), (PCMAN, "PcmanImporter")):
            steps = list(shared_steps(load(path)))
            self.assertEqual([n for n, _ in steps], [name])
            self.assertEqual(len(load(path)["Process"]), 1)
            args = steps[0][1]
            self.assertEqual(args.get("version", ""), "")
            self.assertNotIn("pcman_version", args)

    def test_the_inputs(self):
        pcman = load(PCMAN)
        self.assertEqual(pcman["Input"], {"NAME": "Slack", "PCMAN_TEMPLATE": "slack"})
        self.assertEqual(list(shared_steps(pcman))[0][1],
                         {"pathname": "%pathname%", "pcman_template": "%PCMAN_TEMPLATE%"})
        cimian = load(CIMIAN)
        self.assertEqual(cimian["Input"]["CIMIAN_NAME"], "slack")
        self.assertEqual(cimian["Input"]["CIMIAN_SUBDIRECTORY"], "")
        self.assertEqual(list(shared_steps(cimian))[0][1], {
            "pathname": "%pathname%", "cimian_name": "%CIMIAN_NAME%",
            "cimian_subdirectory": "%CIMIAN_SUBDIRECTORY%", "version": ""})
        self.assertEqual(cimian["Input"]["pkginfo"], {"developer": "Slack Technologies", "display_name": "Slack"})

    def test_no_recipe_sets_a_verified_flag_an_allowance_or_a_machine_setting(self):
        """In the Input, the arguments and the keys of the plist; the Descriptions may name the switches."""
        for path in (DOWNLOAD, CIMIAN, PCMAN):
            recipe = load(path)
            names = set(recipe["Input"])
            for step in recipe["Process"]:
                names |= set(step.get("Arguments", {}))
            for name in NEVER_IN_A_RECIPE:
                with self.subTest(recipe=os.path.basename(path), name=name):
                    self.assertNotIn(name, names)
                    self.assertNotIn("<key>%s</key>" % name, read(path))

    def test_no_stop_on_an_unchanged_download_and_no_latest_only_and_no_blocking_applications(self):
        for path in (DOWNLOAD, CIMIAN, PCMAN):
            text = read(path)
            for name in ("StopProcessingIf", "latest_only", "blocking_applications"):
                self.assertNotIn(name, text)

    def test_nothing_of_the_build_machine_is_in_a_recipe(self):
        for path in (DOWNLOAD, CIMIAN, PCMAN):
            text = read(path)
            for fragment in ("/Users/", "/Volumes/", "C:\\", "~/", ".local", "10.", "192.168."):
                with self.subTest(recipe=os.path.basename(path), fragment=fragment):
                    self.assertNotIn(fragment, text)

    def test_the_descriptions_say_what_was_added_and_what_was_not_run(self):
        for path in (DOWNLOAD, CIMIAN, PCMAN):
            with self.subTest(recipe=os.path.basename(path)):
                text = re.sub(r"\s+", " ", load(path)["Description"])
                self.assertIn(SIGNATURE_SENTENCE, text)
                self.assertNotIn("NOT WORKING", text)

    def test_the_importer_descriptions_say_the_verification_and_the_refusal_without_it(self):
        for path, flag in ((CIMIAN, "cimian_allow_unverified"), (PCMAN, "pcman_allow_unverified")):
            text = re.sub(r"\s+", " ", load(path)["Description"])
            self.assertIn("a real run needs only the dry-run switch", text)
            self.assertIn(flag, text)
            self.assertIn("Identity Version", text)
            self.assertIn("4.53.304.0", text)

    def test_the_download_description_names_the_signer_the_root_and_the_missing_hash(self):
        text = re.sub(r"\s+", " ", load(DOWNLOAD)["Description"])
        for fragment in ("not by a hash", "Slack Technologies, LLC", "San Francisco", "California", "no OU",
                         ROOT, "stopped serving", "4.48.102", "2026-12-11"):
            self.assertIn(fragment, text)


class SharedProcessorTests(unittest.TestCase):
    def test_every_named_shared_processor_is_a_file_of_its_folder(self):
        for path in (DOWNLOAD, CIMIAN, PCMAN):
            for name, _ in shared_steps(load(path)):
                folder = PCMAN_DIR if name == "PcmanImporter" else SHARED_DIR
                self.assertTrue(os.path.isfile(os.path.join(folder, name + ".py")), name)

    def test_the_stub_identifier_is_the_prefix_of_the_processor_names(self):
        stub = load(os.path.join(SHARED_DIR, "SharedProcessors.recipe"))
        self.assertEqual(stub["Identifier"] + "/", SHARED_PREFIX)
        stub = load(os.path.join(PCMAN_DIR, "PcmanProcessors.recipe"))
        self.assertEqual(stub["Identifier"] + "/", PCMAN_PREFIX)

    def test_every_argument_is_a_declared_input(self):
        classes = processor_classes()
        names = set()
        for path in (DOWNLOAD, CIMIAN, PCMAN):
            for name, args in shared_steps(load(path)):
                names.add(name)
                for key in args:
                    with self.subTest(recipe=os.path.basename(path), processor=name, argument=key):
                        self.assertIn(key, classes[name].input_variables)
        self.assertEqual(names, {"AuthenticodeVerifier", "CimianImporter", "PcmanImporter"})

    def test_every_required_input_is_passed_or_has_a_default(self):
        classes = processor_classes()
        for path in (DOWNLOAD, CIMIAN, PCMAN):
            for name, args in shared_steps(load(path)):
                for key, flags in classes[name].input_variables.items():
                    if not flags.get("required") or "default" in flags:
                        continue
                    with self.subTest(recipe=os.path.basename(path), processor=name, input=key):
                        if key in SUPPLIED_BY_THE_MACHINE.get(name, ()):
                            self.assertNotIn(key, args)
                        else:
                            self.assertIn(key, args)

    def test_the_input_that_the_core_downloader_needs_is_there(self):
        step = load(DOWNLOAD)["Process"][0]
        self.assertEqual(step["Processor"], "URLDownloader")
        self.assertTrue(set(step["Arguments"]) <= {"url", "filename", "request_headers", "curl_opts"})

    def test_the_signer_names_only_fields_that_the_verifier_compares(self):
        import AuthenticodeVerifier as verifier
        step = load(DOWNLOAD)["Process"][2]
        fields = getattr(verifier, "SUBJECT_FIELDS", None)
        if fields is not None:
            self.assertTrue(set(step["Arguments"]["expected_signer"]) <= set(fields))


class HygieneTests(unittest.TestCase):
    def files(self):
        for folder, dirs, files in os.walk(RECIPE_DIR):
            dirs[:] = [d for d in dirs if d != "__pycache__"]
            for name in files:
                if not name.endswith(".pyc"):
                    yield os.path.join(folder, name)

    def test_no_file_holds_a_value_that_belongs_to_one_site(self):
        for path in self.files():
            if os.path.basename(path) == "test_recipes.py":
                continue  # this file names the inputs that must not appear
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
            "Slack-Win.download.recipe", "Slack.cimian.recipe", "Slack.pcman.recipe", "README.md",
            os.path.join("tests", "__init__.py"), os.path.join("tests", "test_recipes.py"),
        ]))


class ReadmeTests(unittest.TestCase):
    def setUp(self):
        self.raw = read(README)
        self.text = re.sub(r"\s+", " ", self.raw)

    def test_the_signature_sentence_is_in_the_readme_exactly_once_and_in_its_status_paragraph(self):
        self.assertEqual(self.text.count(SIGNATURE_SENTENCE), 1)
        status = [p for p in self.raw.split("\n\n") if p.startswith("**Status.")]
        self.assertEqual(len(status), 1)
        self.assertIn(SIGNATURE_SENTENCE, re.sub(r"\s+", " ", status[0]))

    def test_the_readme_has_no_working_mark_and_keeps_the_history_of_the_msi(self):
        self.assertNotIn("NOT WORKING", self.text)
        for fragment in ("stopped serving it", "4.48.102", "answered 404", "2026-10-04"):
            self.assertIn(fragment, self.text)

    def test_what_was_read_on_2026_12_11(self):
        for fragment in ("READ on 2026-12-11", "4.53.304", "171839600", "com.tinyspeck.slackdesktop", "4.53.304.0",
                         "10.0.17763.0", "no package dependency", "osslsigncode 2.16",
                         "DigiCert Trusted G4 Code Signing RSA4096 SHA384 2021 CA1", "2026-12-03 00:48:39 GMT",
                         "&redirect=true", "`302`", ROOT):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, self.text)

    def test_the_signer_in_the_readme_is_the_signer_of_the_recipe(self):
        for value in set(SIGNER.values()):
            self.assertIn(value, self.text)
        self.assertIn("no OU", self.text)

    def test_the_not_established_list_is_there(self):
        section = self.text.split("**Not established.**", 1)[1].split("| Recipe |", 1)[0]
        for fragment in ("No run under AutoPkg", "No template exists yet for an MSIX",
                         "a Chocolatey item of the same name", "goes beside it", "No install on a PC",
                         "updates itself between publishes", "installed another way",
                         "a step that removes the older install first"):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, section)

    def test_the_readme_states_no_hash_and_no_recipe_sets_a_flag(self):
        self.assertIn("not by a hash: Slack publishes no hash", self.text)
        self.assertIn("No recipe sets a verified flag or an allowance", self.text)

    def test_the_first_import_has_no_version_no_dependency_and_names_the_identity(self):
        self.assertIn("There is no `--version`", self.text)
        self.assertIn("no dependency", self.text)
        self.assertIn("identity_name: com.tinyspeck.slackdesktop", self.text)
        self.assertIn("Identity Version", self.text)

    def test_the_inputs_of_an_override_are_listed(self):
        section = self.text.split("## The inputs a person sets in an override", 1)[1].split("## With any", 1)[0]
        for name in ("DOWNLOAD_URL", "DOWNLOAD_FILENAME", "CIMIAN_NAME", "CIMIAN_SUBDIRECTORY", "cimian_dry_run",
                     "CIMIAN_REPO", "cimian_architecture", "PCMAN_TEMPLATE", "pcman_dry_run", "pcman_root"):
            self.assertIn(name, section)

    def test_every_make_override_command_names_an_override_folder(self):
        commands = list(re.finditer(r"autopkg make-override([^`\n]*)", self.raw))
        self.assertTrue(commands)
        for match in commands:
            self.assertIn("--override-dir=", match.group(1))

    def test_no_run_of_a_recipe_identifier(self):
        runs = list(re.finditer(r"autopkg run([^`\n]*)", self.raw))
        self.assertTrue(runs)
        for match in runs:
            self.assertNotIn("com.github.", match.group(1))

    def test_every_indented_autopkg_command_carries_the_override_dir_and_the_path(self):
        pattern = re.compile(r"^ {4,}(autopkg (?:run|verify-trust-info|update-trust-info)\b.*)$", re.M)
        commands = [m.group(1) for m in pattern.finditer(self.raw)]
        self.assertGreaterEqual(len(commands), 1)
        for command in commands:
            self.assertRegex(command, r"--override-dir=<the Windows overrides folder> "
                                      r"<the Windows overrides folder>/Slack\.(?:cimian|pcman)\.recipe$")

    def test_no_prose_line_shows_a_full_command_without_the_option(self):
        for match in re.finditer(r"`(autopkg (?:run|verify-trust-info|update-trust-info)[^`]*<[^`]*)`", self.raw):
            self.assertIn("--override-dir=", match.group(1))

    def test_a_bold_paragraph_says_what_happens_without_the_option(self):
        self.assertIn("Without it AutoPkg does not treat the file as an override", self.text)
        self.assertIn("If that line ever appears in a run of an override, stop", self.text)

    def test_the_readme_does_not_claim_a_run_or_an_install(self):
        self.assertIn("Install on one test PC through the Cimian client before the PCs get it: that has never "
                      "been done for this program", self.text)
        self.assertIn("NOT run for this program", self.text)

    def test_the_table_has_the_three_recipes(self):
        for name in ("Slack-Win.download.recipe", "Slack.cimian.recipe", "Slack.pcman.recipe",
                     "com.github.serrc-techops.download.Slack-Win", "com.github.serrc-techops.cimian.Slack",
                     "com.github.serrc-techops.pcman.Slack"):
            self.assertIn(name, self.text)

    def test_the_parent_is_checked_after_make_override(self):
        self.assertIn("`com.github.serrc-techops.cimian.Slack`", self.text)
        self.assertIn("`com.github.serrc-techops.pcman.Slack`", self.text)
        self.assertIn("ParentRecipe", self.text)


if __name__ == "__main__":
    unittest.main()
