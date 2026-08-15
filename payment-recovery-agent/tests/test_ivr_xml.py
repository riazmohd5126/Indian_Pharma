"""
Mechanically enforces CLAUDE.md hard rule 2: the automated-call disclosure
must be the first thing spoken on every call. If someone reorders
SCRIPT_LINES or edits DISCLOSURE out of position, this test fails.
"""

from app.ivr_xml import SCRIPT_LINES, build_answer_xml, audio_file_name
from scripts import hindi_lines


def test_disclosure_is_first_script_line():
    assert SCRIPT_LINES[0] == ("disclosure", hindi_lines.DISCLOSURE)


def test_disclosure_text_is_nonempty_and_unedited():
    # Guards against someone shortening/removing it "for better engagement".
    assert hindi_lines.DISCLOSURE.strip() != ""
    assert "automated call" in hindi_lines.DISCLOSURE


def test_xml_first_play_element_is_the_disclosure_audio():
    xml = build_answer_xml("https://example.com/audio")
    first_play = xml.split("<Play>")[1].split("</Play>")[0]
    assert first_play.endswith(audio_file_name("disclosure"))


def test_xml_hangs_up_after_the_fixed_script():
    xml = build_answer_xml("https://example.com/audio")
    assert xml.strip().endswith("<Hangup/></Response>")
    assert xml.count("<Play>") == len(SCRIPT_LINES)


def test_audio_base_url_trailing_slash_is_normalised():
    xml_with_slash = build_answer_xml("https://example.com/audio/")
    xml_without = build_answer_xml("https://example.com/audio")
    assert xml_with_slash == xml_without
