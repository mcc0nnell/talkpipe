"""Source contracts for the Maven TPVM plugin. Does not invoke Maven."""

from __future__ import annotations

import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from tpvm_compiler import compile_source

ROOT = Path(__file__).resolve().parent
NS = {"m": "http://maven.apache.org/POM/4.1.0"}
FIXTURE = "INPUT FROM range[lower=0, upper=5] | scale[multiplier=2]"


def _text(pom: Path, path: str) -> str:
    tree = ET.parse(pom)
    node = tree.getroot().find(path, NS)
    if node is None or node.text is None:
        raise AssertionError(f"missing {path} in {pom}")
    return node.text.strip()


class MavenPluginSourceTests(unittest.TestCase):
    def test_parent_discovers_children_without_a_module_list(self):
        parent = ROOT / "pom.xml"
        self.assertEqual(_text(parent, "m:modelVersion"), "4.1.0")
        self.assertEqual(_text(parent, "m:artifactId"), "chatterlang-vm-parent")
        self.assertEqual(_text(parent, "m:packaging"), "pom")
        self.assertEqual(ET.parse(parent).getroot().attrib.get("root"), "true")
        xml = parent.read_text(encoding="utf-8")
        self.assertNotIn("<modules>", xml)
        self.assertNotIn("<subprojects>", xml)
        self.assertIn("maven-compiler-plugin", xml)
        self.assertIn("3.16.0", xml)

    def test_java_module_inherits_parent(self):
        pom = (ROOT / "java" / "pom.xml").read_text(encoding="utf-8")
        self.assertIn("<artifactId>tpvm</artifactId>", pom)
        self.assertIn("<relativePath>../pom.xml</relativePath>", pom)
        self.assertNotIn('root="true"', pom)
        self.assertIn("<packaging>jar</packaging>", pom)

    def test_plugin_pom_uses_classic_plugin_api(self):
        pom = (ROOT / "maven-plugin" / "pom.xml").read_text(encoding="utf-8")
        self.assertIn("<packaging>maven-plugin</packaging>", pom)
        self.assertIn("<artifactId>tpvm-maven-plugin</artifactId>", pom)
        self.assertIn("<artifactId>tpvm</artifactId>", pom)
        self.assertIn("maven-plugin-api", pom)
        self.assertIn("3.9.9", pom)
        self.assertIn("maven-plugin-annotations", pom)
        self.assertIn("<goalPrefix>tpvm</goalPrefix>", pom)
        self.assertIn("3.16.0", pom)

    def test_mojo_sources_declare_validate_and_run(self):
        validate = (ROOT / "maven-plugin/src/main/java/org/talkpipe/tpvm/maven/ValidateBytecodeMojo.java").read_text()
        run = (ROOT / "maven-plugin/src/main/java/org/talkpipe/tpvm/maven/RunBytecodeMojo.java").read_text()
        tpvm = (ROOT / "java/src/main/java/org/talkpipe/tpvm/Tpvm.java").read_text()
        self.assertIn('name = "validate"', validate)
        self.assertIn("LifecyclePhase.VALIDATE", validate)
        self.assertIn("threadSafe = true", validate)
        self.assertIn("Tpvm.validate", validate)
        self.assertIn('name = "run"', run)
        self.assertIn('property = "tpvm.program"', run)
        self.assertIn('property = "tpvm.outputFile"', run)
        self.assertIn("Tpvm.execute", run)
        self.assertIn("Tpvm.toJson", run)
        self.assertIn("public static void validate(byte[] data)", tpvm)

    def test_consumer_fixture_is_own_root_and_parent_pins_install(self):
        consumer = ET.parse(ROOT / "fixtures/maven-consumer/pom.xml").getroot()
        self.assertEqual(consumer.attrib.get("root"), "true")
        pinned = []
        for plugin in ET.parse(ROOT / "pom.xml").getroot().findall(
            "m:build/m:pluginManagement/m:plugins/m:plugin", NS
        ):
            artifact = plugin.find("m:artifactId", NS)
            version = plugin.find("m:version", NS)
            if artifact is not None and artifact.text == "maven-install-plugin":
                pinned.append(None if version is None else version.text.strip())
        self.assertEqual(pinned, ["3.2.0"])

    def test_consumer_fixture_bytes_match_real_compiler(self):
        blob = (ROOT / "fixtures/maven-consumer/src/main/tpvm/range-scale.tpvm").read_bytes()
        self.assertEqual(blob, compile_source(FIXTURE))
        consumer = (ROOT / "fixtures/maven-consumer/pom.xml").read_text(encoding="utf-8")
        self.assertIn("<goal>validate</goal>", consumer)
        self.assertIn("<phase>validate</phase>", consumer)
        self.assertNotIn("<modules>", consumer)
