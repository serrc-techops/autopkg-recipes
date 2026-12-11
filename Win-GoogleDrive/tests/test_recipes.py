"""Tests of the two Google Drive recipes. Nothing here runs AutoPkg or uses the network.

The recipes are read as property lists. The step that names our shared
processor is compared with what that processor declares (see
../../Win-SharedProcessors). The shared folder's tests are run separately.

Google publishes no hash for the file: the download is verified by its Authenticode
signature (the shared AuthenticodeVerifier, tested in its own folder). The tests make
sure that the step is where it belongs, with Google's name and the pinned roots, that
the Description of every recipe and the README say what it proves and what not, and
that no recipe invents a checksum.

The signature step was added on 2026-12-10 and ran under AutoPkg 2.9.0 that day in the package tool's recipe: it verified the download, and the import was published: a test
pins that one sentence. Some facts of the
source were fetched by the writer on 2026-10-02 (the address, the size and the date of
the file): the README's first paragraph says which, and a test checks it. The version label is
read from the EXE by the shared processor WindowsExeVersion: the tests check that
the recipes use it as the brief says (a step after EndOfCheckPhase, the label passed
on as pcman_version) and compare its arguments with what it declares.
"""
import os
import plistlib
import re
import subprocess
import sys
import unittest

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
RECIPE_DIR = os.path.dirname(TESTS_DIR)
SHARED_DIR = os.path.join(os.path.dirname(RECIPE_DIR), "Win-SharedProcessors")
SHARED_TESTS_DIR = os.path.join(SHARED_DIR, "tests")
PCMAN_DIR = os.path.join(os.path.dirname(RECIPE_DIR), "Win-PcmanProcessors")
PCMAN_TESTS_DIR = os.path.join(PCMAN_DIR, "tests")
if SHARED_TESTS_DIR not in sys.path:
    sys.path.insert(0, SHARED_TESTS_DIR)

if PCMAN_TESTS_DIR not in sys.path:
    sys.path.insert(0, PCMAN_TESTS_DIR)

import _win_support  # noqa: E402,F401  (installs the autopkglib stand-in, imports the processors)
import _pcman_support  # noqa: E402,F401  (the stand-in for the package tool, and its processor)
import test_public_repository as shared_hygiene  # noqa: E402

IDENTIFIER_PREFIX = "com.github.serrc-techops"
SHARED_PREFIX = IDENTIFIER_PREFIX + ".SharedProcessors/"
PCMAN_PREFIX = IDENTIFIER_PREFIX + ".PcmanProcessors/"
DOWNLOAD = os.path.join(RECIPE_DIR, "GoogleDrive-Win.download.recipe")
CIMIAN = os.path.join(RECIPE_DIR, "GoogleDrive.cimian.recipe")
PCMAN = os.path.join(RECIPE_DIR, "GoogleDrive.pcman.recipe")
README = os.path.join(RECIPE_DIR, "README.md")
# Processors that are part of AutoPkg itself.
CORE_PROCESSORS = ("URLDownloader", "EndOfCheckPhase")
# Required inputs that a recipe must NOT pass: they come from AutoPkg's
# preferences or the override on the machine that runs it.
SUPPLIED_BY_THE_MACHINE = {"PcmanImporter": {"pcman_root"}}
# Inputs that must never appear in a recipe of this repository.
NEVER_IN_A_RECIPE = ("pcman_root", "pcman_dry_run", "pcman_python", "pcman_path", "pcman_cimian_repo",
                     "pcman_config", "pcman_cimian_catalogs", "pcman_state_dir", "pcman_timeout")
# The one sentence that says that the step ran under AutoPkg 2.9.0 in the package tool's recipe (here and in the
# download recipe, the package tool's recipe and the README), and the one of the Cimian recipe, which was not run.
CIMIAN_SENTENCE = "The signature step was added on 2026-12-10 and ran under AutoPkg 2.9.0 that day in the other import recipe of this folder, not in this one: it verified the download, and that import was published. This recipe was NOT run with the step."
NOT_RUN_SENTENCE = "The signature step was added on 2026-12-10 and ran under AutoPkg 2.9.0 that day in the package tool's recipe: it verified the download, and the import was published."
SIGNER = {"CN": "Google LLC", "O": "Google LLC", "L": "Mountain View", "ST": "California", "C": "US"}
HEX_64 = re.compile(r"(?i)\b[0-9a-f]{64}\b")
# File names of recipes in repositories that the build machine has (read in the
# survey of the earlier readings). AutoPkg takes the first match by name and says
# nothing, so none of our file names may be one of these.
NAMES_OF_OTHER_REPOSITORIES = (
    "Zoom-Win.download", "Zoom64-Win.download", "GoogleChrome-Win.download", "GoogleChrome-Win64.download",
    "7zip-Win64.download", "Zoom.munki", "GoogleChrome.munki", "Zoom.download", "GoogleChrome.download",
    "GoogleDrive.download", "GoogleDrive.munki", "GoogleDriveFS.download", "GoogleDriveFS.munki",
)


def load(path):
    with open(path, "rb") as handle:
        return plistlib.load(handle)


def read(path):
    with open(path, "r", encoding="utf-8") as handle:
        return handle.read()


def processor_classes():
    import importlib
    classes = {}
    for name in ("PcmanImporter", "CimianImporter", "ChecksumVerifier", "GitHubAssetDigest", "WindowsExeVersion",
                 "AuthenticodeVerifier"):
        classes[name] = getattr(importlib.import_module(name), name)
    return classes


def shared_steps(recipe):
    """The steps that name a processor of this repository, of either folder: (name, arguments)."""
    for step in recipe["Process"]:
        for prefix in (SHARED_PREFIX, PCMAN_PREFIX):
            if step["Processor"].startswith(prefix):
                yield step["Processor"][len(prefix):], step.get("Arguments", {})


def first_sentence(text):
    return re.split(r"(?<=[.!?])\s", text.strip(), maxsplit=1)[0]


class RecipeFileTests(unittest.TestCase):
    def test_both_files_are_valid_property_lists(self):
        for path in (DOWNLOAD, PCMAN):
            with self.subTest(path=os.path.basename(path)):
                result = subprocess.run(["plutil", "-lint", path], capture_output=True, text=True) \
                    if os.path.exists("/usr/bin/plutil") else None
                if result is not None:
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                recipe = load(path)
                for key in ("Description", "Identifier", "Input", "MinimumVersion", "Process"):
                    self.assertIn(key, recipe)

    def test_identifiers_and_parent(self):
        download, cimian = load(DOWNLOAD), load(PCMAN)
        self.assertEqual(download["Identifier"], IDENTIFIER_PREFIX + ".download.GoogleDrive-Win")
        self.assertEqual(cimian["Identifier"], IDENTIFIER_PREFIX + ".pcman.GoogleDrive")
        self.assertEqual(cimian["ParentRecipe"], download["Identifier"])
        self.assertNotIn("ParentRecipe", download)

    def test_the_download_steps_in_order(self):
        steps = [step["Processor"] for step in load(DOWNLOAD)["Process"]]
        self.assertEqual(steps, ["URLDownloader", "EndOfCheckPhase", SHARED_PREFIX + "AuthenticodeVerifier",
                                 SHARED_PREFIX + "WindowsExeVersion"])

    def test_the_version_step_comes_after_the_end_of_the_check_phase_with_only_the_pathname(self):
        steps = load(DOWNLOAD)["Process"]
        names = [step["Processor"] for step in steps]
        self.assertGreater(names.index(SHARED_PREFIX + "WindowsExeVersion"), names.index("EndOfCheckPhase"))
        self.assertEqual(steps[-1].get("Arguments"), {"pathname": "%pathname%"})
        # nothing of the processor's inputs is changed: set_version stays at its default
        self.assertNotIn("set_version", read(DOWNLOAD))

    def test_there_is_exactly_one_version_step_and_it_is_in_the_download_recipe_only(self):
        self.assertEqual(read(DOWNLOAD).count("WindowsExeVersion</string>"), 1)
        self.assertNotIn("WindowsExeVersion</string>", read(PCMAN))

    def test_the_pcman_recipe_has_one_step(self):
        steps = [step["Processor"] for step in load(PCMAN)["Process"]]
        self.assertEqual(steps, [PCMAN_PREFIX + "PcmanImporter"])

    def test_the_downloader_arguments(self):
        recipe = load(DOWNLOAD)
        args = recipe["Process"][0]["Arguments"]
        self.assertEqual(args["url"], "%DOWNLOAD_URL%")
        self.assertEqual(recipe["Input"]["DOWNLOAD_URL"], "https://dl.google.com/drive-file-stream/GoogleDriveSetup.exe")
        self.assertTrue(recipe["Input"]["DOWNLOAD_URL"].startswith("https://"))

    def test_the_file_name_of_the_address_ends_in_exe_so_no_file_name_is_set(self):
        recipe = load(DOWNLOAD)
        url = recipe["Input"]["DOWNLOAD_URL"]
        self.assertNotIn("?", url)
        self.assertTrue(url.rsplit("/", 1)[-1].endswith(".exe"))
        self.assertNotIn("filename", recipe["Process"][0]["Arguments"])

    def test_the_address_is_the_one_that_was_read_and_has_no_version_in_it(self):
        url = load(DOWNLOAD)["Input"]["DOWNLOAD_URL"]
        self.assertEqual(url, "https://dl.google.com/drive-file-stream/GoogleDriveSetup.exe")
        self.assertIsNone(re.search(r"[0-9]", url.rsplit("/", 1)[-1]))

    def test_the_download_recipe_has_no_parent(self):
        self.assertNotIn("ParentRecipe", read(DOWNLOAD))

    def test_the_download_description_says_what_was_fetched_and_what_was_not_rehearsed(self):
        text = re.sub(r"\s+", " ", load(DOWNLOAD)["Description"])
        self.assertIn("The address, the size and the date of the file were read by the writer on 2026-10-02", text)
        self.assertIn("the recipe without the signature step ran under AutoPkg on 2026-10-04 (see the README)", text)
        self.assertIn(NOT_RUN_SENTENCE, text)

    def test_the_download_description_says_that_the_version_is_read_from_the_exe(self):
        text = re.sub(r"\s+", " ", load(DOWNLOAD)["Description"])
        self.assertIn("reads the version from the EXE itself with the shared processor WindowsExeVersion", text)
        self.assertIn("the address has no version in it", text)

    def test_the_pcman_description_says_where_the_label_comes_from(self):
        text = re.sub(r"\s+", " ", load(PCMAN)["Description"])
        self.assertIn("the recipe passes the version that the download recipe's WindowsExeVersion step read from the EXE itself", text)
        self.assertIn("The label must equal what a person reads in the file's properties", text)
        self.assertIn(NOT_RUN_SENTENCE, text)

    def test_no_description_claims_a_rehearsal(self):
        for path in (DOWNLOAD, PCMAN):
            text = load(path)["Description"]
            self.assertNotIn("Rehearsed", text)
            self.assertNotIn("rehearsed on", text)

    def test_the_inputs_of_the_pcman_recipe(self):
        recipe = load(PCMAN)
        self.assertEqual(recipe["Input"]["NAME"], "GoogleDrive")
        self.assertEqual(recipe["Input"]["PCMAN_TEMPLATE"], "googledrive")
        args = recipe["Process"][0]["Arguments"]
        self.assertEqual(args, {"pathname": "%pathname%", "pcman_template": "%PCMAN_TEMPLATE%",
                                "pcman_version": "%version%"})

    def test_no_file_name_of_ours_is_the_name_of_a_recipe_in_another_repository(self):
        ours = [name[: -len(".recipe")].casefold() for name in (os.path.basename(DOWNLOAD), os.path.basename(PCMAN))]
        for other in NAMES_OF_OTHER_REPOSITORIES:
            self.assertNotIn(other.casefold(), ours)
        for name in ours:
            self.assertNotIn(name, [other.casefold() for other in NAMES_OF_OTHER_REPOSITORIES])

    def test_the_template_keeps_the_name_that_the_readme_names(self):
        self.assertEqual(load(PCMAN)["Input"]["PCMAN_TEMPLATE"], "googledrive")

    def test_the_label_of_an_exe_is_passed_from_the_processor_and_from_nothing_else(self):
        """An EXE needs pcman_version. It is the `version` that WindowsExeVersion
        outputs, never a value written in the recipe, an input or a hash."""
        self.assertNotIn("pcman_version", read(DOWNLOAD))
        text = read(PCMAN)
        self.assertEqual(text.count("<key>pcman_version</key>"), 1)
        self.assertIn("<key>pcman_version</key>\n                    <string>%version%</string>", text)
        for key in ("VERSION", "PCMAN_VERSION", "LABEL"):
            self.assertNotIn("<key>%s</key>" % key, text)
            self.assertNotIn("<key>%s</key>" % key, read(DOWNLOAD))
        for path in (DOWNLOAD, PCMAN):
            self.assertNotIn("exe_product_version", read(path))
            self.assertNotIn("exe_file_version", read(path))

    def test_the_processor_that_gives_the_label_declares_the_output_the_recipe_uses(self):
        self.assertIn("version", processor_classes()["WindowsExeVersion"].output_variables)
        self.assertIn("pathname", processor_classes()["WindowsExeVersion"].input_variables)

    def test_no_stop_on_an_unchanged_download_and_no_latest_only(self):
        for path in (DOWNLOAD, PCMAN):
            text = read(path)
            self.assertNotIn("StopProcessingIf", text)
            self.assertNotIn("latest_only", text)

    def test_no_blocking_applications(self):
        for path in (DOWNLOAD, PCMAN):
            self.assertNotIn("blocking_applications", read(path))

    def test_nothing_of_the_build_machine_is_in_a_recipe(self):
        for path in (DOWNLOAD, PCMAN):
            text = read(path)
            for name in NEVER_IN_A_RECIPE:
                self.assertNotIn("<key>%s</key>" % name, text)
            for name in ("catalogs", "catalog", "pcman_catalogs", "path", "repo", "directory"):
                self.assertNotIn("<key>%s</key>" % name, text)

    def test_no_value_of_a_recipe_is_a_path_or_a_catalog(self):
        for path in (DOWNLOAD, PCMAN):
            recipe = load(path)
            values = list(recipe["Input"].values())
            for step in recipe["Process"]:
                values.extend(step.get("Arguments", {}).values())
            for value in values:
                if not isinstance(value, str) or value.startswith("https://"):
                    continue
                with self.subTest(path=os.path.basename(path), value=value):
                    self.assertFalse(value.startswith(("/", "~", ".")), value)
                    self.assertNotIn("\\", value)
                    self.assertNotIn("Production", value)
                    self.assertNotIn("Testing", value)


def flat(text):
    return re.sub(r"\s+", " ", text)


class SignatureTests(unittest.TestCase):
    """The download is verified by its signature. The step comes right after EndOfCheckPhase, on the downloaded
    file, and the recipes say what it proves and what not."""

    def step(self):
        steps = [step for step in load(DOWNLOAD)["Process"] if step["Processor"].endswith("/AuthenticodeVerifier")]
        self.assertEqual(len(steps), 1)
        return steps[0]

    def test_the_step_is_right_after_the_check_phase_and_checks_the_downloaded_file(self):
        names = [step["Processor"] for step in load(DOWNLOAD)["Process"]]
        self.assertEqual(names.index("EndOfCheckPhase") + 1, names.index(SHARED_PREFIX + "AuthenticodeVerifier"))
        self.assertLess(names.index(SHARED_PREFIX + "AuthenticodeVerifier"), names.index(SHARED_PREFIX + "WindowsExeVersion"))
        self.assertEqual(self.step()["Arguments"]["pathname"], "%pathname%")
        self.assertNotIn("AuthenticodeVerifier</string>", read(PCMAN))
        self.assertNotIn("AuthenticodeVerifier</string>", read(CIMIAN))

    def test_the_arguments_are_ones_the_processor_declares_with_googles_name_and_the_pinned_roots(self):
        import AuthenticodeVerifier
        arguments = self.step()["Arguments"]
        for key in arguments:
            self.assertIn(key, AuthenticodeVerifier.AuthenticodeVerifier.input_variables)
        self.assertEqual(sorted(arguments), ["code_signing_roots", "expected_signer", "pathname", "timestamp_roots"])
        self.assertEqual(arguments["expected_signer"], SIGNER)
        self.assertNotIn("OU", arguments["expected_signer"])
        self.assertEqual(arguments["code_signing_roots"], ["digicert-trusted-root-g4"])
        self.assertEqual(arguments["timestamp_roots"], ["digicert-trusted-root-g4"])
        for name in arguments["code_signing_roots"] + arguments["timestamp_roots"]:
            self.assertIn(name, AuthenticodeVerifier.PINNED_ROOTS)
        self.assertNotIn("osslsigncode_path", arguments)
        # the digest algorithms are the processor's default: nothing is said about them here
        self.assertNotIn("digest_algorithms", read(DOWNLOAD))

    def test_the_signature_pair_is_what_both_importers_accept(self):
        import AuthenticodeVerifier
        import CimianImporter
        import PcmanImporter
        outputs = AuthenticodeVerifier.AuthenticodeVerifier.output_variables
        for module in (CimianImporter, PcmanImporter):
            self.assertIn(module.SIGNATURE_FLAG_VARIABLE, outputs)
            self.assertIn(module.SIGNATURE_HASH_VARIABLE, outputs)

    def test_every_description_says_how_the_download_is_verified(self):
        self.assertIn("verified by its Authenticode signature, not by a hash", first_sentence(load(DOWNLOAD)["Description"]))
        for path in (CIMIAN, PCMAN):
            with self.subTest(path=os.path.basename(path)):
                self.assertIn("verified by the signature step of the download recipe",
                              first_sentence(load(path)["Description"]))
                self.assertNotIn("NOT verified yet", load(path)["Description"])

    def test_the_download_description_says_what_is_checked_and_what_is_not(self):
        text = flat(load(DOWNLOAD)["Description"])
        for needle in ("Google publishes no hash for the file", "AuthenticodeVerifier",
                       "CN and O Google LLC, L Mountain View, ST California, C US, and no OU",
                       "digicert-trusted-root-g4", "verified timestamp", "CRLs",
                       "signature_verified and signature_sha256",
                       "does not prove that a release that Google itself signed is harmless",
                       "not the intermediate's", "needs osslsigncode", NOT_RUN_SENTENCE,
                       "Read on 2026-12-10 with osslsigncode from the file that this recipe downloaded that day",
                       "280797848 bytes", "2026-11-09 22:08:15 GMT",
                       "DigiCert Trusted G4 Code Signing RSA4096 SHA384 2021 CA1", "DigiCert Trusted Root G4"):
            self.assertIn(needle, text)
        self.assertNotIn("is not part of this recipe", text)
        self.assertNotIn("pcman_allow_unverified", text)
        self.assertNotIn("cimian_allow_unverified", text)

    def test_the_child_descriptions_name_the_flag_of_each_importer_for_a_run_without_the_step(self):
        cimian = flat(load(CIMIAN)["Description"])
        self.assertIn("Without that step CimianImporter refuses a real run unless the override sets "
                      "cimian_allow_unverified to true", cimian)
        self.assertNotIn("pcman", cimian)
        pcman = flat(load(PCMAN)["Description"])
        self.assertIn("Without that step the shared importer refuses a real run unless the override sets "
                      "pcman_allow_unverified to true", pcman)
        for text in (cimian, pcman):
            self.assertIn("published, NOT verified", text)
            self.assertIn("so a real run needs only the dry-run switch of the override", text)
            self.assertNotIn("NOT rehearsed", text)
        self.assertIn(NOT_RUN_SENTENCE, pcman)
        self.assertIn(CIMIAN_SENTENCE, cimian)

    def test_the_pcman_description_says_what_is_not_established_about_what_still_protects(self):
        text = flat(load(PCMAN)["Description"])
        self.assertIn("Whether the package tool has a check of the product for an EXE, like its upgrade code check "
                      "for an MSI, was NOT established", text)
        self.assertNotIn("refuses an MSI whose upgrade code differs", text)
        self.assertIn("pcman_dry_run", text)
        self.assertIn("dry run", text)

    def test_no_recipe_sets_the_allowance_or_a_verified_flag_itself(self):
        for path in (DOWNLOAD, CIMIAN, PCMAN):
            text = read(path)
            for word in ("<key>pcman_allow_unverified</key>", "<key>cimian_allow_unverified</key>",
                         "<key>checksum_verified</key>", "<key>signature_verified</key>",
                         "<key>signature_sha256</key>", "<key>checksum_sha256</key>"):
                self.assertNotIn(word, text)

    def test_no_recipe_invents_a_checksum_step(self):
        for path in (DOWNLOAD, CIMIAN, PCMAN):
            text = read(path)
            for word in ("ChecksumVerifier", "GitHubAssetDigest", "expected_sha256", "CodeSignatureVerifier"):
                self.assertNotIn(word, text)
            self.assertIsNone(HEX_64.search(text))

    def test_the_readme_opens_with_a_status_line_and_a_signature_line_both_bold(self):
        lines = [line for line in read(README).splitlines() if line.strip()]
        self.assertTrue(lines[0].startswith("# "))
        self.assertTrue(lines[1].startswith("A Windows recipe pair: Google Drive for desktop, the `.exe` installer"))
        status, signature = lines[2], lines[3]
        self.assertTrue(status.startswith("**Status. Run on 2026-10-04 under AutoPkg 2.9.0, as follows."), status[:100])
        self.assertTrue(status.endswith("**"))
        self.assertTrue(signature.startswith("**Verified by its signature, not by a hash:"), signature[:60])
        self.assertTrue(signature.endswith("**"))
        for needle in ("Google publishes no hash for the file", "`AuthenticodeVerifier`", "Google LLC",
                       NOT_RUN_SENTENCE, "the importers then accept a real run",
                       "A real run of this recipe was REFUSED on 2026-10-04, before that step was part of the recipe "
                       "(see the status line above), and nothing has been installed on a PC",
                       "pcman import <file> --template googledrive --version <label>", "the label of an EXE"):
            self.assertIn(needle, signature)
        self.assertNotIn("The download is NOT verified", signature)
        self.assertNotIn("Do not set it before", signature)
        # the sentence is in two places of the README only
        self.assertEqual(read(README).count(NOT_RUN_SENTENCE), 2)  # the paragraph and "Read on 2026-12-10"
        self.assertEqual(signature.count(NOT_RUN_SENTENCE), 1)
        self.assertEqual(signature.count("The Cimian recipe (`GoogleDrive.cimian`) was NOT run with the step, and the version that the run published (the four numbers 134, 0, 1 and 0 joined by dots) was not installed on a PC."), 1)

    def test_the_status_line_says_what_was_fetched_and_what_was_not_established(self):
        status = [line for line in read(README).splitlines() if line.startswith("**Status.")][0]
        text = flat(status)
        for needle in (
                "Some facts of the source were fetched by the writer on 2026-10-02, before those runs:",
                "`https://dl.google.com/drive-file-stream/GoogleDriveSetup.exe` answered 200 with no redirect, "
                "291173528 bytes, last modified 2026-10-01 14:26 GMT",
                "the address holds no version, and no hash was found for the file",
                "NOT established:",
                "that Google publishes no hash for this file",
                "the writer saw none and knows of none",
                "That run was made before the signature step was added to this recipe",
                "The real file (291173528 bytes, downloaded from that address) was also read with `WindowsExeVersion` on 2026-10-02",
                "it has a version resource",
                "are both the four numbers 131, 0, 2 and 0 joined by dots",
                "`exe_product_name` is `Google Drive`",
                "so `version` is those four numbers, with no text in them",
                "equals the version number that Google publishes for Drive",
                "that the package tool has a check of the product for an EXE",
                "the silent switch on a PC and the path of the installed program",
                "that Google's server answers the questions that AutoPkg asks about a changed file",
                "any install on a PC",
                "The first install on a test PC is the check of what is NOT established",
                "When a run fails, STOP: nothing was written",
                "correct the recipe, and only then look at the trust information",
                "Never accept new trust information first"):
            self.assertIn(needle, text)
        self.assertNotIn("Rehearsed on", read(README))
        for gone in ("the name of the template item", "`googledrive` is the proposed name", "any run with AutoPkg",
                     "that Google publishes no hash or signature check for this file"):
            self.assertNotIn(gone, text)
        # the version resource is no longer on the NOT list
        self.assertNotIn("that the file has a version resource", text)
        self.assertNotIn("was NOT run on this file", text)

    def test_the_readme_has_a_section_on_the_label_with_the_two_lines_of_the_processor(self):
        text = flat(read(README))
        self.assertIn("## The label", text)
        self.assertIn("`version is ..., taken from ...`", text)
        self.assertIn("the ProductVersion string when that is numbers and dots only, else the four numbers of the "
                      "fixed file information", text)
        self.assertIn("compare them with the file's properties on a Windows PC", text)
        self.assertLess(text.index("## The label"), text.index("## a."))

    def test_the_readme_says_that_drive_updates_itself_so_a_hosted_version_is_a_floor(self):
        text = flat(read(README))
        self.assertIn("Drive updates itself on the PCs, so a hosted version sets a floor", text)
        self.assertIn("the owner's remark of 2026-10-01", text)

    def test_the_readme_says_what_the_signature_proves_and_what_not(self):
        text = flat(read(README))
        for needle in ("**The download is verified by its signature.**", "`CN=Google LLC`", "`O=Google LLC`",
                       "`L=Mountain View`", "`ST=California`", "`C=US`", "and no `OU`",
                       "`digicert-trusted-root-g4`", "DigiCert Trusted Root G4",
                       "the step stops the run until a person has looked and changed the recipe",
                       "**Read on 2026-12-10**", "`GoogleDriveSetup.exe`, 280797848 bytes",
                       "2026-11-09 22:08:15 GMT", "`DigiCert Trusted G4 Code Signing RSA4096 SHA384 2021 CA1`",
                       "`DigiCert SHA256 RSA4096 Timestamp Responder 2026 1`",
                       "**What the run on 2026-12-10 showed.**", "AuthenticodeVerifier: Signature verified:",
                       "**What is NOT established.** That the Cimian recipe accepts the file with the step",
                       "**What the signature does not prove.**",
                       "a bad release that Google itself signed passes",
                       "only the signing certificate's CRL is read",
                       "an older one that is still valid can be handed over",
                       "That the certificates inside the signature are Google's",
                       "an older release, or another program that Google signed, passes this step",
                       "**The step needs `osslsigncode`**", "`signature_verified` and `signature_sha256`",
                       "**The label.**", "**The same product.**",
                       "For an MSI the package tool refuses a different upgrade code",
                       "Whether it has an equivalent check for an EXE was NOT established by the writer",
                       "Without the signature step, a file of another product, or with other content"):
            self.assertIn(needle, text)
        for gone in ("Nothing proves that the downloaded file is what Google published",
                     "proves nothing about where the file came from",
                     "What remains does not replace a verification",
                     "a real run is refused before the package tool starts"):
            self.assertNotIn(gone, text)
        # nothing claims more than the run showed
        for claim in ("it passed", "the step passed", "was accepted by the step", "Checked on"):
            self.assertNotIn(claim, text)

    def test_the_readme_says_nothing_of_the_digest_algorithms(self):
        self.assertNotIn("digest_algorithms", read(README))

    def test_the_real_run_steps_need_only_the_dry_run_switch(self):
        text = read(README)
        self.assertIn("## d. Switch a real run on\n", text)
        self.assertIn("### 4. Switch a real run on\n", text)
        self.assertNotIn("NOT YET", text)
        self.assertNotIn("**Not yet.**", text)
        self.assertLess(text.index("**Status."), text.index("**Verified by its signature"))
        self.assertLess(text.index("**Verified by its signature"), text.index("## a."))
        self.assertIn("That one line is enough: the signature step verifies the download.", flat(text))
        self.assertIn("The signature step verifies the download, so one line in the override is enough", flat(text))

    def test_the_hand_command_uses_the_template_and_the_label(self):
        """S2: after the template exists, `pcman import` without --template would make a second item.
        An EXE needs its label."""
        text = read(README)
        self.assertNotIn("with the same command", text)
        match = re.search(r"\n    (pcman import <the file> --template googledrive[^\n]*)\n", text)
        self.assertTrue(match)
        self.assertIn("--version <the label>", match.group(1))
        self.assertNotIn("--name", match.group(1))
        self.assertNotIn("--build", match.group(1))
        self.assertIn("it makes no second item", flat(text))
        # the only `pcman import` with --name is the first import of step a.3
        first_imports = [m for m in re.finditer(r"pcman import [^`]*?--name", text)]
        self.assertEqual(len(first_imports), 1)
        self.assertLess(first_imports[0].start(), text.index("## b."))

    def test_the_override_lines_that_allow_an_unverified_run_are_kept_for_a_run_without_the_step(self):
        text = read(README)
        self.assertIn("Add :Input:pcman_dry_run bool false", text)
        self.assertIn("Add :Input:pcman_allow_unverified bool true", text)
        self.assertIn("Add :Input:cimian_dry_run bool false", text)
        self.assertIn("Add :Input:cimian_allow_unverified bool true", text)
        self.assertIn("Both lines are needed", text)
        self.assertIn("**Without the signature step**", text)
        self.assertIn("**Only when the signature step cannot be used**", text)
        self.assertIn("**Only when a person has decided to accept an unverified download**", flat(text))
        # the real text of the refusal, as the shared importer gives it
        import PcmanImporter
        refusal = "The download was not verified: %s. Nothing was published." % PcmanImporter.UNVERIFIED_REASON
        self.assertIn(refusal, flat(text))
        self.assertIn("published, NOT verified", text)
        self.assertIn("published WITHOUT a verified download", text)
        # the first override line of each way is the dry-run switch alone
        self.assertLess(text.index("## d. Switch a real run on"), text.index("**Without the signature step**"))

    def test_the_readme_needs_the_tool_in_both_ways(self):
        text = read(README)
        self.assertEqual(text.count("`osslsigncode` on the build machine"), 2)
        self.assertEqual(text.count("brew install osslsigncode"), 3)  # the two steps and "What the signature does not prove"


class SharedProcessorTests(unittest.TestCase):
    def test_every_named_processor_exists(self):
        for path in (DOWNLOAD, PCMAN):
            for step in load(path)["Process"]:
                name = step["Processor"]
                if name.startswith(SHARED_PREFIX):
                    self.assertTrue(os.path.isfile(os.path.join(SHARED_DIR, name[len(SHARED_PREFIX):] + ".py")), name)
                elif name.startswith(PCMAN_PREFIX):
                    self.assertTrue(os.path.isfile(os.path.join(PCMAN_DIR, name[len(PCMAN_PREFIX):] + ".py")), name)
                elif name not in CORE_PROCESSORS:
                    self.assertTrue(os.path.isfile(os.path.join(RECIPE_DIR, name + ".py")), name)

    def test_the_stub_identifier_is_the_prefix_of_the_processor_names(self):
        stub = load(os.path.join(SHARED_DIR, "SharedProcessors.recipe"))
        self.assertEqual(stub["Identifier"] + "/", SHARED_PREFIX)

    def test_every_argument_is_a_declared_input(self):
        classes = processor_classes()
        for path in (DOWNLOAD, PCMAN):
            for name, args in shared_steps(load(path)):
                for key in args:
                    with self.subTest(recipe=os.path.basename(path), processor=name, argument=key):
                        self.assertIn(key, classes[name].input_variables)

    def test_every_required_input_is_passed_or_comes_from_the_machine(self):
        classes = processor_classes()
        for path in (DOWNLOAD, PCMAN):
            for name, args in shared_steps(load(path)):
                for key, flags in classes[name].input_variables.items():
                    if not flags.get("required") or "default" in flags:
                        continue
                    with self.subTest(recipe=os.path.basename(path), processor=name, input=key):
                        if key in SUPPLIED_BY_THE_MACHINE.get(name, ()):
                            self.assertNotIn(key, args)
                        else:
                            self.assertIn(key, args)

    def test_the_input_that_a_core_processor_needs_is_there(self):
        """URLDownloader needs `url`; the recipe passes it."""
        self.assertIn("url", load(DOWNLOAD)["Process"][0]["Arguments"])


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
            "GoogleDrive-Win.download.recipe", "GoogleDrive.cimian.recipe", "GoogleDrive.pcman.recipe", "README.md",
            os.path.join("tests", "__init__.py"), os.path.join("tests", "test_recipes.py"),
        ]))


class ReadmeTests(unittest.TestCase):
    """The README must not teach what the rehearsal of 7-Zip showed to be wrong."""

    def setUp(self):
        self.raw = read(README)
        self.text = re.sub(r"\s+", " ", self.raw)

    def test_every_make_override_command_names_an_override_folder(self):
        commands = list(re.finditer(r"autopkg make-override([^`\n]*(?:\n[ \t]+--[^\n`]*)?)", self.raw))
        self.assertTrue(commands)
        for match in commands:
            self.assertIn("--override-dir=", match.group(1))

    def test_no_run_of_a_recipe_identifier(self):
        runs = list(re.finditer(r"autopkg run([^`\n]*)", self.raw))
        self.assertTrue(runs)
        for match in runs:
            self.assertNotIn("com.github.", match.group(1))

    def operator_commands(self):
        """The lines of an operator step that run autopkg: indented four spaces or more."""
        pattern = re.compile(r"^ {4,}(autopkg (?:run|verify-trust-info|update-trust-info)\b.*)$", re.M)
        return [match.group(1) for match in pattern.finditer(self.raw)]

    def test_every_run_and_every_trust_command_carries_the_override_dir_and_the_path(self):
        """An override outside AutoPkg's configured override folders loses its trust check
        unless the folder is named on the command line (AutoPkg 2.9.0)."""
        commands = self.operator_commands()
        self.assertEqual(len([c for c in commands if c.startswith("autopkg run")]), 6)
        self.assertEqual(len([c for c in commands if c.startswith("autopkg verify-trust-info")]), 4)
        self.assertEqual(len([c for c in commands if c.startswith("autopkg update-trust-info")]), 2)
        for command in commands:
            with self.subTest(command=command):
                self.assertRegex(
                    command,
                    r"^autopkg (run|verify-trust-info|update-trust-info)( -vv?)? "
                    r"--override-dir=<the Windows overrides folder> "
                    r"<the Windows overrides folder>/GoogleDrive\.(?:cimian|pcman)\.recipe$",
                )

    def test_no_autopkg_command_line_is_missed_by_the_indent_rule(self):
        """An operator's command that is not indented four spaces (or is indented
        less) must still be counted: every line that begins with an autopkg
        command is one of the lines checked above, and `autopkg run ` occurs
        three times in the whole file."""
        pattern = r"^[ \t]*autopkg (?:run|verify-trust-info|update-trust-info)\b"
        at_line_start = re.findall(pattern, self.raw, re.M)
        self.assertEqual(len(at_line_start), len(self.operator_commands()))
        self.assertEqual(len(re.findall(r"autopkg run ", self.raw)), 6)

    def test_no_prose_line_shows_a_full_command_without_the_option(self):
        for match in re.finditer(r"`(autopkg (?:run|verify-trust-info|update-trust-info)[^`]*<[^`]*)`", self.raw):
            self.assertIn("--override-dir=", match.group(1))

    def test_a_bold_paragraph_says_why_and_what_to_do_when_the_warning_appears(self):
        self.assertIn("## Run every override with `--override-dir`", self.raw)
        i = self.raw.index("## Run every override with `--override-dir`")
        paragraph = re.sub(r"\s+", " ", self.raw[i:i + 2500])
        for needle in ("**Give `--override-dir=<the Windows overrides folder>` to every `autopkg run`",
                       "skips the trust check with one warning line", "is missing trust info",
                       "a changed processor is not caught", "If that line ever appears in a run of an override, stop: the run was not checked.**",
                       "`FAIL_RECIPES_WITHOUT_TRUST_INFO`", "not set on the build machine today",
                       "change how the Mac recipes run", "owner's decision"):
            self.assertIn(needle, paragraph)
        self.assertLess(i, self.raw.index("## a."))

    def test_the_steps_of_the_rehearsal_are_there(self):
        for needle in ("pcman catalogs", "pcman versions googledrive", "PlistBuddy", "verify-trust-info",
                       "update-trust-info", "Failed local trust verification", "Nothing new",
                       "DRY RUN", "--build", "repo-add", "-string", "make-override"):
            self.assertIn(needle, self.text)

    def test_the_name_check_comes_before_the_override_and_the_parent_is_read_after_it(self):
        text = read(README)
        check = text.index("autopkg list-recipes | grep -i GoogleDrive-Win")
        override = text.index("    autopkg make-override --override-dir=")
        self.assertLess(check, override)
        self.assertIn("First check that no other recipe has the same name.", text)
        self.assertIn("Each name must be listed once, from this repository.", text)
        self.assertIn("autopkg list-recipes | grep -i GoogleDrive.pcman", text)
        self.assertIn("read\n`ParentRecipe`", text)
        step = re.sub(r"\s+", " ", text[override:])
        self.assertIn(
            "**Open the written file and read `ParentRecipe`: it must be "
            "`com.github.serrc-techops.pcman.GoogleDrive`**",
            step,
        )
        self.assertIn("com.github.serrc-techops.pcman.GoogleDrive", text[override:])

    def test_the_readme_says_that_the_label_is_the_installers_version_and_nothing_compares_it(self):
        heading = "## The label is the installer's version, and nothing compares it with the product's"
        self.assertIn(heading, self.raw)
        start = self.text.index(heading)
        section = self.text[start:self.text.index("## Run every override")]
        for needle in ("the `ProductVersion` of the downloaded setup file", "`GoogleDriveSetup.exe`",
                       "No step of this recipe compares the two",
                       "the recipe has no other version to compare it with",
                       "the address has none, and the recipe reads no other page",
                       "would still publish under the setup file's number",
                       "that number orders the versions in the repository",
                       "does not check this at any run", "A person checks it, at the first dry run",
                       "with `-v`", "the Details tab", "Nobody has looked at the properties on a PC",
                       "Google's release notes for administrators", "stop and tell the owner before anything is published",
                       "Nobody has done that comparison"):
            self.assertIn(needle, section)
        self.assertLess(self.raw.index(heading), self.raw.index("## a."))
        step = self.raw[self.raw.index("## c."):self.raw.index("## d.")]
        self.assertIn("autopkg run -v --override-dir=", step)

    def test_the_readme_states_no_hash(self):
        """S7: a README that states a SHA-256 (64 hex digits) could be taken for a check."""
        self.assertIsNone(HEX_64.search(self.raw))

    def test_the_first_import_has_the_label_and_keeps_the_template_name(self):
        match = re.search(r"pcman import ([^`]*?--build)", self.raw, re.S)
        self.assertTrue(match)
        command = re.sub(r"\s+", " ", match.group(1))
        self.assertIn("--name googledrive", command)
        self.assertIn("--version <the label that the first dry run prints>", command)
        self.assertIn("--no-prompt", command)

    def test_the_first_import_is_the_form_that_ran_on_2026_10_04_with_the_equals_sign_and_no_install_path(self):
        """The switch begins with `-`: it must be given as `--install-arguments=--silent`. It is from Google's
        help page for administrators and was not tested on a PC. No install path was given."""
        match = re.search(r"pcman import ([^`]*?--build)", self.raw, re.S)
        command = re.sub(r"\s+", " ", match.group(1))
        for flag in ("--display-name", "--category", "--developer", "--description", "--directory",
                     "--install-arguments=--silent", "--architectures x64", "--icon"):
            self.assertIn(flag, command)
        self.assertNotIn("--install-path", command)
        self.assertNotIn("--install-arguments --silent", command)
        for switch in ("/S ", "/silent", "/quiet", "/qn", "/VERYSILENT"):
            self.assertNotIn(switch, command + " ")
        self.assertNotIn("Program Files", command)
        step = re.sub(r"\s+", " ", self.raw[self.raw.index("3. **The template item"):self.raw.index("## b.")])
        for needle in ("Give the switch as `--install-arguments=--silent`, with the equals sign",
                       "`--install-arguments --silent` fails with `argument --install-arguments: expected one argument` (exit 2)",
                       "**used on 2026-10-04, not tested on a PC**", "Google's help page for administrators, \"Set up Drive for desktop\"",
                       "`--install-path` was left out because the installed program's folder carries the version"):
            self.assertIn(needle, step)

    def test_the_readme_does_not_claim_a_rehearsal_of_this_folder(self):
        self.assertNotIn("Rehearsed on", self.raw)
        self.assertNotIn("`pcman catalogs` was NOT run either", self.text)
        self.assertIn("carries `--override-dir`", self.text)
        self.assertIn("A real run of this recipe was REFUSED on 2026-10-04, before that step was part of the recipe (see the status line above), and nothing has been installed on a PC", self.text)
        self.assertNotIn("has NOT been run by anyone", self.text)
        self.assertIn("the signature line was seen on 2026-12-10 in this recipe's dry run", self.text)

    def test_the_readme_says_what_to_do_when_the_server_does_not_answer_the_changed_file_question(self):
        self.assertIn("whether this server answers that question is NOT established", self.text)
        self.assertIn("If the address answers \"not found\" or \"access denied\", Google moved the file", self.text)


def _text(path):
    with open(path, "r", encoding="utf-8") as handle:
        return handle.read()


class RealRunReadmeTests(unittest.TestCase):
    """What the README says of the first import and the real run of 2026-10-04 (AutoPkg 2.9.0). """

    def setUp(self):
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "README.md"), "r", encoding="utf-8") as handle:
            self.raw = handle.read()
        self.text = re.sub(r"\s+", " ", self.raw)
        self.status = re.sub(r"\s+", " ", [line for line in self.raw.splitlines() if line.startswith("**Status.")][0])

    def test_the_status_line_says_what_ran_on_2026_10_04(self):
        for needle in ("The first import (the command of step a.3 below, run with `--no-prompt` and `--build`) made the template `googledrive` (an EXE item, label of four numbers read from the file's fixed file information, the first of them `131`, architectures `x64`)", '`make-override` with `--override-dir`, `ParentRecipe` right, `verify-trust-info` OK, `pcman_dry_run` false', 'the importer REFUSED the run with `The download was not verified:', '(exit 70)', '`pcman_allow_unverified` was not set', "The override downloaded the file again about ten minutes after the first import, and its hash was the imported file's", '`Nothing new: googledrive <label> exists already ...` with exit 3', 'went beside the Chocolatey item `googledrive` (version 1.0) without any option of the tool', 'the Chocolatey item file and its `googledrive-1.0` pkginfo remain until a person removes them by hand', '`pcman validate` warns that the item has two versions until then', '`pcman catalogs` ran once for all the new items together (2026-10-04)', '`All` and `Production`, 106 items each', 'The file is a 64-bit PE file (read from its header)', 'The silent switch `--silent` was used on 2026-10-04', 'it was NOT tested on a PC', '`--install-arguments --silent` fails with `argument --install-arguments: expected one argument` (exit 2)', 'has NO install check until a person adds one', 'Still NOT established after those runs: that the switch installs silently on a PC; an install check; any install'):
            self.assertIn(needle, self.status)

    def test_the_readme_says_the_rest_of_it(self):
        for needle in ('an item of the kind `choco` is not the template',):
            self.assertIn(needle, self.text)

    def test_the_first_import_step_says_what_worked(self):
        step = re.sub(r"\s+", " ", self.raw[self.raw.index("3. **The template item"):self.raw.index("## b.")])
        for needle in ('in the form that ran on 2026-10-04', '--install-arguments=--silent', 'an item of the kind `choco` is not the template'):
            self.assertIn(needle, step)

    def test_nothing_that_was_not_tested_is_called_tested(self):
        for claim in ('was tested on a PC', 'the switch is established'):
            self.assertNotIn(claim, self.text)

    def test_the_second_run_line_is_not_promised_for_a_fresh_override(self):
        self.assertIn("the first run of a fresh override printed the line `Nothing new: ...` after it had downloaded the file again", self.text)
        self.assertIn("a new override gets a new cache folder", self.text)


class FlagNameTests(unittest.TestCase):
    """The cimian recipe's flag for an unverified download is `cimian_allow_unverified`; `pcman_allow_unverified` is the package tool's.
    The download recipe names neither: its step verifies the file."""

    def test_the_descriptions_name_the_flag_of_each_recipe_correctly(self):
        text = re.sub(r"\s+", " ", load(DOWNLOAD)["Description"])
        self.assertNotIn("cimian_allow_unverified", text)
        self.assertNotIn("pcman_allow_unverified", text)
        for path, flag in ((CIMIAN, "cimian_allow_unverified"), (PCMAN, "pcman_allow_unverified")):
            self.assertIn("unless the override sets %s to true" % flag, load(path)["Description"])
        self.assertNotIn("unless the override sets pcman_allow_unverified", load(CIMIAN)["Description"])
        self.assertNotIn("unless the override sets cimian_allow_unverified", load(PCMAN)["Description"])


class CimianVersionArgumentTextTests(unittest.TestCase):
    """The cimian recipe passes the label to `CimianImporter` as `version`; only the pcman recipe passes `pcman_version`."""

    def test_no_sentence_says_that_the_cimian_recipe_passes_pcman_version(self):
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "README.md"), "r", encoding="utf-8") as handle:
            text = re.sub(r"\s+", " ", handle.read())
        for sentence in re.split(r"(?<=[.;])\s", text):
            if re.search(r"cimian recipe passes", sentence) and "pcman_version" in sentence:
                self.assertIn("pcman recipe", sentence)  # `pcman_version` is named only as the pcman recipe's argument
        self.assertEqual(text.count("the cimian recipe passes that `version` as `pcman_version`"), 0)


class CimianRecipeTests(unittest.TestCase):
    """The recipe for any Cimian repository: its only step is CimianImporter, and nothing of the
    package tool is in it. The package tool's recipe is the old recipe under its new name."""

    def test_the_three_recipes_are_property_lists_with_the_keys_that_autopkg_reads(self):
        for path in (DOWNLOAD, CIMIAN, PCMAN):
            with self.subTest(path=os.path.basename(path)):
                result = subprocess.run(["plutil", "-lint", path], capture_output=True, text=True) \
                    if os.path.exists("/usr/bin/plutil") else None
                if result is not None:
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                recipe = load(path)
                for key in ("Description", "Identifier", "Input", "MinimumVersion", "Process"):
                    self.assertIn(key, recipe)

    def test_identifiers_and_parents(self):
        download, cimian, pcman = load(DOWNLOAD), load(CIMIAN), load(PCMAN)
        self.assertEqual(cimian["Identifier"], IDENTIFIER_PREFIX + ".cimian.GoogleDrive")
        self.assertEqual(pcman["Identifier"], IDENTIFIER_PREFIX + ".pcman.GoogleDrive")
        self.assertEqual(cimian["ParentRecipe"], download["Identifier"])
        self.assertEqual(pcman["ParentRecipe"], download["Identifier"])
        self.assertNotEqual(cimian["Identifier"], pcman["Identifier"])
        self.assertEqual(cimian["MinimumVersion"], pcman["MinimumVersion"])
        self.assertTrue(CIMIAN.endswith("GoogleDrive.cimian.recipe"))
        self.assertTrue(PCMAN.endswith("GoogleDrive.pcman.recipe"))

    def test_the_only_step_is_the_cimian_importer(self):
        steps = [step["Processor"] for step in load(CIMIAN)["Process"]]
        self.assertEqual(steps, [SHARED_PREFIX + "CimianImporter"])

    def test_the_inputs_and_the_arguments(self):
        recipe = load(CIMIAN)
        self.assertEqual(recipe["Input"]["NAME"], load(PCMAN)["Input"]["NAME"])
        self.assertEqual(recipe["Input"]["CIMIAN_NAME"], load(PCMAN)["Input"]["PCMAN_TEMPLATE"])
        self.assertEqual(recipe["Input"]["CIMIAN_NAME"], "googledrive")
        self.assertEqual(recipe["Input"]["CIMIAN_SUBDIRECTORY"], "")
        self.assertEqual(sorted(recipe["Input"]), ["CIMIAN_NAME", "CIMIAN_SUBDIRECTORY", "NAME", "pkginfo"])
        self.assertEqual(recipe["Process"][0]["Arguments"], {
            "pathname": "%pathname%", "cimian_name": "%CIMIAN_NAME%",
            "cimian_subdirectory": "%CIMIAN_SUBDIRECTORY%", "version": "%version%"})

    def test_the_pkginfo_gives_only_what_the_readme_states(self):
        self.assertEqual(load(CIMIAN)["Input"]["pkginfo"], {'display_name': 'Google Drive', 'developer': 'Google'})

    def test_the_version_argument_is_the_exes_label_or_empty_for_an_msi(self):
        argument = load(CIMIAN)["Process"][0]["Arguments"]["version"]
        if "exe" == "exe":
            self.assertEqual(argument, "%version%")
        else:
            self.assertEqual(argument, "")  # the MSI's own ProductVersion, not a tag that an earlier step set

    def test_the_package_tool_recipe_is_the_old_recipe_with_the_new_processor_name(self):
        recipe = load(PCMAN)
        steps = [step["Processor"] for step in recipe["Process"]]
        self.assertEqual(steps, [PCMAN_PREFIX + "PcmanImporter"])
        self.assertEqual(recipe["Input"]["PCMAN_TEMPLATE"], "googledrive")
        arguments = recipe["Process"][0]["Arguments"]
        self.assertEqual(arguments["pathname"], "%pathname%")
        self.assertEqual(arguments["pcman_template"], "%PCMAN_TEMPLATE%")
        self.assertEqual("pcman_version" in arguments, "exe" == "exe")

    def test_nothing_of_the_package_tool_is_in_the_cimian_recipe(self):
        text = _text(CIMIAN).lower()
        for word in ("pcman", "package tool", "template item"):
            self.assertNotIn(word, text)

    def test_every_argument_is_a_declared_input_and_every_required_input_is_given(self):
        declared = _win_support.cimian.CimianImporter.input_variables
        arguments = load(CIMIAN)["Process"][0]["Arguments"]
        for key in arguments:
            self.assertIn(key, declared)
        for key, flags in declared.items():
            if flags.get("required") and "default" not in flags:
                self.assertIn(key, arguments)

    def test_what_the_machine_decides_is_not_in_the_cimian_recipe(self):
        text = _text(CIMIAN)
        for name in ("cimian_repo", "cimian_dry_run", "cimian_allow_unverified", "cimian_path", "cimian_catalogs",
                     "msi_product_code", "msi_upgrade_code", "checksum_verified", "checksum_sha256",
                     "signature_verified", "signature_sha256", "CIMIAN_REPO"):
            self.assertNotIn("<key>%s</key>" % name, text)

    def test_no_stop_on_an_unchanged_download_and_no_latest_only_and_no_blocking_applications(self):
        text = _text(CIMIAN)
        for word in ("StopProcessingIf", "latest_only", "blocking_applications"):
            self.assertNotIn(word, text)

    def test_no_value_of_the_cimian_recipe_is_a_path_a_catalog_or_a_hash(self):
        recipe = load(CIMIAN)
        values = [value for value in recipe["Input"].values() if isinstance(value, str)]
        values.extend(value for value in recipe["Process"][0]["Arguments"].values() if isinstance(value, str))
        for value in values:
            self.assertFalse(value.startswith(("/", "~", ".")), value)
            self.assertNotIn("Production", value)
            self.assertNotIn("Testing", value)
        self.assertIsNone(re.search(r"(?i)\b[0-9a-f]{64}\b", _text(CIMIAN)))

    def test_the_description_says_what_a_reader_must_know(self):
        description = load(CIMIAN)["Description"]
        for needle in ("CimianImporter", "dry run", "cimian_dry_run", "CIMIAN_REPO", "says that nothing is new"):
            self.assertIn(needle, description)
        self.assertNotIn("pcman", description)
        self.assertNotIn("package tool", description)

    def test_the_description_says_that_another_upgrade_code_is_refused_where_the_old_one_said_so(self):
        description = load(CIMIAN)["Description"]
        if "refuses an MSI whose upgrade code differs from the template's" in load(PCMAN)["Description"]:
            self.assertIn("It refuses an MSI whose upgrade code differs from the template's unless the override sets "
                          "cimian_allow_product_change to true", description)
        self.assertNotIn("warns when an MSI", description)

    def test_the_description_of_a_verified_download_says_so_first(self):
        description = load(CIMIAN)["Description"]
        self.assertTrue(description.startswith("This import is verified by the signature step of the download recipe"))
        self.assertIn("cimian_allow_unverified", description)
        self.assertIn("published, NOT verified", description)
        self.assertNotIn("NOT verified yet", description)

    def test_the_cimian_recipe_names_only_the_shared_importer_and_it_is_in_the_shared_folder(self):
        for step in load(CIMIAN)["Process"]:
            self.assertEqual(step["Processor"], SHARED_PREFIX + "CimianImporter")
            self.assertTrue(os.path.isfile(os.path.join(SHARED_DIR, "CimianImporter.py")))


class CimianReadmeTests(unittest.TestCase):
    """The README has two ways, in this order: any Cimian repository, then the package tool."""

    def setUp(self):
        self.raw = _text(os.path.join(RECIPE_DIR, "README.md"))
        self.generic = self.raw[self.raw.index("## With any Cimian repository"):self.raw.index("## With the package tool (pcman)")]
        self.tool = self.raw[self.raw.index("## With the package tool (pcman)"):self.raw.index("\n## Tests")]

    @staticmethod
    def commands(text, name):
        return [line.strip() for line in text.splitlines() if re.match(r"^\s*autopkg %s\b" % name, line)]

    def test_the_sections_come_in_this_order(self):
        positions = [self.raw.index(mark) for mark in (
            "## Run every override with `--override-dir`", "## With any Cimian repository",
            "## With the package tool (pcman)", "## a. ", "## g. ", "## Other facts", "## Tests")]
        self.assertEqual(positions, sorted(positions))
        self.assertEqual(len(set(positions)), len(positions))

    def test_the_table_has_the_three_recipes(self):
        for name, identifier in (("GoogleDrive.cimian.recipe", "com.github.serrc-techops.cimian.GoogleDrive"),
                                 ("GoogleDrive.pcman.recipe", "com.github.serrc-techops.pcman.GoogleDrive")):
            rows = [line for line in self.raw.splitlines() if line.startswith("| `%s` | `%s` |" % (name, identifier))]
            self.assertEqual(len(rows), 1, name)
        self.assertIn("`CimianImporter`", [line for line in self.raw.splitlines() if line.startswith("| `GoogleDrive.cimian.recipe`")][0])
        self.assertIn("`pcman`", [line for line in self.raw.splitlines() if line.startswith("| `GoogleDrive.pcman.recipe`")][0])

    def test_the_generic_way_has_the_same_steps_as_the_package_tools(self):
        self.assertEqual(len(self.commands(self.generic, "run")), 3)
        self.assertEqual(len(self.commands(self.generic, "verify-trust-info")), 2)
        self.assertEqual(len(self.commands(self.generic, "update-trust-info")), 1)
        self.assertEqual(len(self.commands(self.generic, "make-override")), 1)
        self.assertEqual(len(self.commands(self.generic, "repo-add")), 1)
        for heading in ("### 1. What must exist first", "### 2. Make the override INTO THE WINDOWS OVERRIDES FOLDER",
                        "### 3. First try: a dry run", "### 5. The real run, the catalogs, the second run",
                        "### 6. When a recipe or a processor changes upstream", "### A share that is not mounted"):
            self.assertIn(heading, self.generic)
        self.assertIn("### 4. Switch a real run on", self.generic)

    def test_every_command_of_each_way_names_its_own_recipe_and_the_override_dir(self):
        for text, recipe, other in ((self.generic, "GoogleDrive.cimian", "GoogleDrive.pcman"), (self.tool, "GoogleDrive.pcman", "GoogleDrive.cimian")):
            for name in ("run", "verify-trust-info", "update-trust-info", "make-override"):
                for command in self.commands(text, name):
                    with self.subTest(command=command):
                        self.assertIn("--override-dir=", command)
                        self.assertIn(recipe, command)
                        self.assertNotIn(other, command)
        self.assertEqual(len(self.commands(self.tool, "run")), 3)
        self.assertEqual(len(self.commands(self.tool, "make-override")), 1)

    def test_the_generic_way_runs_an_override_by_path_and_never_a_recipe_identifier(self):
        for command in self.commands(self.generic, "run"):
            self.assertNotIn("com.github.", command)
            self.assertRegex(command, r"--override-dir=<the Windows overrides folder> <the Windows overrides folder>/GoogleDrive\.cimian\.recipe$")

    def test_the_generic_way_names_nothing_of_the_package_tool_to_run(self):
        for word in ("pcman import", "pcman catalogs", "pcman versions", "pcman_root", "pcman_python", "PCMAN_TEMPLATE", "PcmanImporter"):
            self.assertNotIn(word, self.generic)
        self.assertIn("no package tool", self.generic)

    def test_the_generic_way_gives_the_preference_the_switch_and_the_catalogs(self):
        for needle in ("defaults write com.github.autopkg CIMIAN_REPO -string", "Add :Input:cimian_dry_run bool false",
                       "Cimian's `makecatalogs`", "`CIMIAN_NAME`", "`CIMIAN_SUBDIRECTORY`", "WARNING: DRY RUN. Nothing was written, because cimian_dry_run is on.",
                       "windowsadmins/cimian", "e10498b", "ParentRecipe"):
            self.assertIn(needle, self.generic)
        self.assertNotIn("-k cimian_dry_run=false instead", self.generic.replace("Do not use `-k cimian_dry_run=false` instead", ""))

    def test_the_lines_that_the_generic_way_quotes_are_in_the_processor(self):
        source = _text(os.path.join(SHARED_DIR, "CimianImporter.py"))
        for fragment in ("WARNING: DRY RUN. Nothing was written, because cimian_dry_run is on.", "Would write ", "No template: the pkginfo is built from the inputs.",
                         "Nothing new: ", "Published ", "Build the catalogs with makecatalogs."):
            self.assertIn(fragment, source)
            self.assertIn(fragment.split(". ")[0] if fragment.startswith("WARNING") else fragment.strip(), self.generic.replace("`", ""))

    def test_the_generic_way_says_what_a_person_completes_by_hand(self):
        if "exe" == "exe":
            self.assertIn("What a person completes by hand for an `.exe`", self.generic)
            self.assertIn("an install check", self.generic)
            self.assertIn("StatusService.cs:194-219", self.generic)
            self.assertIn("does NOT give the silent arguments", self.generic)
            self.assertNotIn("installer: {args: [/S]}", self.generic.replace("`installer: {args: [...]}`", ""))
        else:
            self.assertIn("For an `.msi` nothing needs completing for a silent install", self.generic)
            self.assertIn("InstallerService.cs:936-948", self.generic)
            self.assertIn("`msiinfo`", self.generic)
            self.assertIn("This recipe cannot run without it", self.generic)
            self.assertIn("an argument of a step wins over an override's `Input`", self.generic)
            self.assertIn("`cimian_allow_product_change`", self.generic)
            self.assertIn("or that has none where the template's item had one", self.generic)

    def test_the_recipes_pkginfo_does_not_change_a_template_says_the_generic_way(self):
        for needle in ("The recipe's `pkginfo` does not change a template", "a NOTE names each",
                       "`cimian_pkginfo_wins` set to true in the override", "`cimian_architecture`"):
            self.assertIn(needle, self.generic)

    def test_the_parent_recipe_is_the_recipe_the_override_was_made_from(self):
        self.assertIn("`ParentRecipe`: it must be `com.github.serrc-techops.cimian.GoogleDrive`**", self.generic.replace("\n", " "))
        self.assertIn("`ParentRecipe`: it must be `com.github.serrc-techops.pcman.GoogleDrive`**", self.tool.replace("\n", " "))
        for text in (self.generic, self.tool):
            self.assertNotIn("it must be `com.github.serrc-techops.download.", text.replace("\n", " "))

    def test_an_override_of_the_old_cimian_recipe_is_to_be_made_again_for_the_package_tool(self):
        self.assertIn("An override that was made from the old `GoogleDrive.cimian.recipe`", self.tool)
        self.assertIn("must be made again from `GoogleDrive.pcman.recipe`", self.tool)
        self.assertIn("An override that was made from this recipe before the recipes were separated", self.generic)

    def test_the_condition_of_never_overwrites_is_said(self):
        self.assertIn("do not run two runs of one item at the same time", self.generic)

    def test_the_generic_way_states_no_hash_and_no_made_up_label(self):
        self.assertIsNone(re.search(r"(?i)\b[0-9a-f]{64}\b", self.generic))
        self.assertNotIn("Published googledrive", self.generic)

    def test_the_generic_way_says_that_the_signature_verifies_and_needs_the_tool(self):
        self.assertIn("**The download of this program is verified by its signature**", self.generic)
        self.assertNotIn("**The download of this program is NOT verified**", self.generic)
        self.assertIn("**`osslsigncode` on the build machine**", self.generic)
        self.assertIn("### 4. Switch a real run on\n", self.generic)
        self.assertNotIn("NOT YET", self.generic)
        self.assertIn("**Only when the signature step cannot be used**", self.generic)
        self.assertIn("Add :Input:cimian_allow_unverified bool true", self.generic)
        self.assertLess(self.generic.index("Add :Input:cimian_dry_run bool false"), self.generic.index("Add :Input:cimian_allow_unverified bool true"))

    def test_the_package_tools_way_says_the_tool_is_not_in_this_repository(self):
        self.assertIn("**not part of this repository**", self.tool)
        self.assertIn("`PcmanImporter` of `../Win-PcmanProcessors/`", self.tool)
        self.assertIn("GoogleDrive.pcman", self.tool)

    def test_the_processors_are_named_in_their_new_folders(self):
        self.assertNotIn("SharedProcessors/PcmanImporter", self.raw)
        self.assertNotIn("PcmanImporter` is in `../Win-SharedProcessors", self.raw)


class CimianChainTests(_win_support.RepoTestCase):
    """The chain of this program with the real CimianImporter and a temporary repository: the steps of the
    download recipe leave their variables in the run, the recipe's own step reads them."""

    VERIFIED = True

    def run_chain(self, installer, tag="9.9.9", label="1.2.3", **extra):
        """What the recipe's step is given, with the substitutions that AutoPkg makes. `tag` is a version that an
        earlier step of the download recipe may have left in the run (a release tag, say); `label` is what
        WindowsExeVersion leaves in `version` for an .exe."""
        recipe = load(CIMIAN)
        run = {"pathname": installer, "version": label if "exe" == "exe" else tag}
        if self.VERIFIED:
            # what the signature step leaves in the run for this file (the step itself is tested in its own folder)
            run["signature_verified"] = True
            run["signature_sha256"] = _win_support.sha256_hex(installer)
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

    def installer(self):
        return self.exe if "exe" == "exe" else self.msi

    @_win_support.needs_yaml
    def test_the_chain_publishes_into_an_empty_repository_as_the_recipes_inputs_say(self):
        if not self.VERIFIED:
            with self.assertRaises(_win_support.ProcessorError):
                self.run_chain(self.installer())
            processor, messages = self.run_chain(self.installer(), cimian_allow_unverified=True)
            self.assertEqual(processor.env["cimian_importer_summary_result"]["data"]["result"], "published, NOT verified")
        else:
            processor, messages = self.run_chain(self.installer())
            self.assertEqual([m for m in messages if m.startswith("WARNING: published WITHOUT")], [])
            self.assertEqual(processor.env["cimian_importer_summary_result"]["data"]["result"], "published")
        new = self.read_pkginfo("Example-Chain-%s.yaml" % processor.env["cimian_version_imported"])
        self.assertEqual(new["name"], "Example-Chain")
        for key, value in load(CIMIAN)["Input"]["pkginfo"].items():
            if isinstance(value, dict):
                for inner, expected in value.items():
                    self.assertEqual(new[key][inner], expected)
            else:
                self.assertEqual(new[key], value)
        self.assertEqual(new["installer"]["type"], "exe")
        self.assertEqual(new["installer"]["hash"], _win_support.sha256_hex(self.installer()))

    @_win_support.needs_yaml
    def test_the_version_is_the_label_of_an_exe_and_the_products_own_for_an_msi(self):
        if "exe" == "exe":
            processor, _ = self.run_chain(self.exe, label="1.2.3")
            self.assertEqual(processor.env["cimian_version_imported"], "1.2.3")
        else:
            self.msiinfo_says(stdout=_win_support.property_export(version="2.5.0"))
            processor, _ = self.run_chain(self.msi, tag="9.9.9")
            self.assertEqual(processor.env["cimian_version_imported"], "2.5.0")  # not the tag of the run

    @_win_support.needs_yaml
    def test_the_recipes_pkginfo_does_not_change_an_item_that_the_repository_has(self):
        """A template wins over the recipe's own pkginfo: the display name of the recipe does not rename an
        existing item, and the recipe's arguments are not added beside the template's."""
        head = "display_name: Template Name\nversion: 1.0.0\ncatalogs:\n- Production\ninstaller:\n  location: apps/Example-Chain-1.0.0.exe\n"
        if "exe" == "exe":
            body = ("  hash: " + "a" * 64 + "\n  type: exe\n  switches:\n  - /TEMPLATE-SWITCH\n"
                    "check:\n  file:\n    path: C:" + chr(92) + "Example" + chr(92) + "example.exe\n    version: 1.0.0\nname: Example-Chain\n")
        else:
            body = ("  hash: " + "a" * 64 + "\n  type: msi\ninstalls:\n- type: msi\n  product_code: '{AAAAAAAA-0000-0000-0000-000000000001}'\n"
                    "  upgrade_code: '" + _win_support.UPGRADE_CODE + "'\n  version: 1.0.0\nname: Example-Chain\n")
        self.put_pkginfo("apps/Example-Chain-1.0.0.yaml", head + body)
        template = self.read_pkginfo("apps/Example-Chain-1.0.0.yaml")
        processor, messages = self.run_chain(self.installer())
        new = self.read_pkginfo("apps/Example-Chain-%s.yaml" % processor.env["cimian_version_imported"])
        for key, value in load(CIMIAN)["Input"]["pkginfo"].items():
            if key in template:
                self.assertEqual(new[key], template[key], key)
                self.assertTrue(any(m.startswith("NOTE: pkginfo's %s differs from the template's and is not used" % key) for m in messages), key)
            else:
                self.assertEqual(new[key], value, key)
        self.assertEqual(new["display_name"], "Template Name")
        if "exe" == "exe":
            self.assertEqual(new["installer"]["switches"], ["/TEMPLATE-SWITCH"])
            self.assertNotIn("args", new["installer"])

    @_win_support.needs_yaml
    def test_a_second_run_with_the_same_file_has_nothing_new(self):
        self.run_chain(self.installer())
        before = self.repo_tree()
        processor, messages = self.run_chain(self.installer())
        self.assertEqual(processor.env["cimian_result"], "nothing-new")
        self.assertEqual(self.repo_tree(), before)


if __name__ == "__main__":
    unittest.main()
