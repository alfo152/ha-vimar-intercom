"""Test del parser SIP di sip_client (funzione pura _parse) e del digest."""

from custom_components.vimar_intercom import sip_client as sip
from custom_components.vimar_intercom import sip_message

RESP_200 = (
    "SIP/2.0 200 OK\r\n"
    "Via: SIP/2.0/UDP 192.168.0.10:5060;branch=z9hG4bKabc;rport=5060\r\n"
    "From: <sip:12345@example.ipvdes.vimar.cloud>;tag=123\r\n"
    "To: <sip:55002@example.ipvdes.vimar.cloud>;tag=456\r\n"
    "Call-ID: abcdefghij\r\n"
    "CSeq: 7 MESSAGE\r\n"
    "Content-Length: 0\r\n\r\n"
)

MSG_IN = (
    "MESSAGE sip:12345@192.168.0.10:5060 SIP/2.0\r\n"
    "Via: SIP/2.0/UDP 192.168.1.50:5060;branch=z9hG4bKxyz\r\n"
    "From: <sip:55002@example.ipvdes.vimar.cloud>;tag=t1\r\n"
    "To: <sip:12345@example.ipvdes.vimar.cloud>\r\n"
    "Call-ID: kkkkkkkkkk\r\n"
    "CSeq: 1 MESSAGE\r\n"
    "Panda: blue\r\n"
    "Content-Type: text/plain\r\n"
    "Content-Length: 12\r\n\r\n"
    "VOICEMAIL;ON"
)


def test_parse_response_code_and_headers():
    code, hdrs, *rest = sip._parse(RESP_200)
    assert code == 200
    assert hdrs.get("call-id") == "abcdefghij"
    assert "cseq" in hdrs


def test_parse_incoming_message_body():
    parsed = sip._parse(MSG_IN)
    code = parsed[0]
    hdrs = parsed[1]
    assert code == "MESSAGE"  # _parse restituisce il metodo SIP per le request, non un intero
    assert hdrs.get("panda") == "blue"
    # il body deve essere disponibile in uno degli elementi restituiti
    assert any(isinstance(x, str) and "VOICEMAIL;ON" in x for x in parsed[2:]) or "VOICEMAIL;ON" in str(parsed)


def test_parse_garbage_does_not_raise():
    for junk in ("", "\r\n\r\n", "SIP/2.0\r\n", "MESSAGE\r\nContent-Length: 999\r\n\r\nx"):
        sip._parse(junk)


def test_call_id_and_tag_helpers():
    _, hdrs, *_ = sip._parse(RESP_200)
    assert sip._call_id(hdrs) == "abcdefghij"
    assert sip._tag(hdrs.get("to", "")) == "456"


# ─── Header helpers of sip_message ───────────────────────────────────────────

def test_reasons_skips_empty_values_and_normalises_case():
    _, hdrs, *_ = sip._parse(
        "CANCEL sip:12345@192.168.0.10 SIP/2.0\r\n"
        'Reason: , sip ; Cause=200 ;TEXT="Call completed elsewhere",\r\n'
        "Reason: Q.850;cause=16;flag\r\n\r\n")
    assert sip._reasons(hdrs) == [
        ("SIP", {"cause": "200", "text": '"Call completed elsewhere"'}),
        ("Q.850", {"cause": "16"}),
    ]


def test_reasons_reads_a_header_dict_built_by_hand():
    assert sip._reasons({"reason": "SIP;cause=200"}) == [("SIP", {"cause": "200"})]
    assert sip._reasons({"reason": ""}) == [] and sip._reasons({}) == []


def test_split_unquoted_keeps_quoted_separators_and_escapes():
    assert sip_message._split_unquoted('a; b="x;y" ;c', ";") == ["a", 'b="x;y"', "c"]
    assert sip_message._split_unquoted(r'text="a \";b";c', ";") == [r'text="a \";b"', "c"]
    assert sip_message._split_unquoted("", ",") == [""]


def test_via_block_repeats_every_via_in_order():
    _, hdrs, *_ = sip._parse(
        "BYE sip:12345@192.168.0.10 SIP/2.0\r\n"
        "Via: SIP/2.0/UDP 192.168.0.7:5060;branch=z9hG4bKa\r\n"
        "Via: SIP/2.0/UDP 192.168.0.8:5060;branch=z9hG4bKb\r\n\r\n")
    assert sip._via_block(hdrs) == ("Via: SIP/2.0/UDP 192.168.0.7:5060;branch=z9hG4bKa\r\n"
                                    "Via: SIP/2.0/UDP 192.168.0.8:5060;branch=z9hG4bKb\r\n")


def test_via_block_of_a_header_dict_built_by_hand():
    assert sip._via_block({"via": "SIP/2.0/UDP 192.168.0.7"}) == "Via: SIP/2.0/UDP 192.168.0.7\r\n"
    assert sip._via_block({}) == "Via: \r\n"


def test_compact_header_names_read_as_their_long_form():
    """RFC 3261 7.3.3: a UA must accept the short header names. A BYE with `v:` used to be
    answered with an empty Via, which the peer drops."""
    _, hdrs, *_ = sip._parse(
        "BYE sip:12345@192.168.0.10 SIP/2.0\r\n"
        "v: SIP/2.0/UDP 192.168.0.7:5060;branch=z9hG4bKa\r\n"
        "V: SIP/2.0/UDP 192.168.0.8:5060;branch=z9hG4bKb\r\n"
        "f: <sip:55002@192.168.0.7>;tag=t1\r\n"
        "t: <sip:12345@192.168.0.10>;tag=t2\r\n"
        "i: cid-compact\r\n"
        "m: <sip:55002@192.168.0.7:5060>\r\n"
        "c: text/plain\r\n"
        "l: 0\r\n\r\n")
    assert sip._via_block(hdrs) == ("Via: SIP/2.0/UDP 192.168.0.7:5060;branch=z9hG4bKa\r\n"
                                    "Via: SIP/2.0/UDP 192.168.0.8:5060;branch=z9hG4bKb\r\n")
    assert sip._call_id(hdrs) == "cid-compact"
    assert sip._tag(hdrs["from"]) == "t1" and sip._tag(hdrs["to"]) == "t2"
    assert hdrs["_contact_all"] == ["<sip:55002@192.168.0.7:5060>"]
    assert hdrs["content-type"] == "text/plain" and hdrs["content-length"] == "0"


def test_angle_uri_with_and_without_brackets():
    assert sip._angle_uri('"Targa" <sip:55001@192.168.0.5:5060;transport=udp>;tag=1') == \
        "sip:55001@192.168.0.5:5060;transport=udp"
    assert sip._angle_uri("sip:55001@192.168.0.5;tag=1") == "sip:55001@192.168.0.5"


def test_a_quoted_display_name_does_not_lend_its_brackets_or_tag():
    """RFC 3261 25.1: a quoted display name may hold `<`, `>`, `;` and `\\"`. The URI
    is the one in brackets after it, and the tag the header's own parameter: a
    caller named "Rossi <casa>" became the URI `casa` (caller id, ring log, the
    BYE's To), one with `>` an empty URI, and `;tag=` in the name the dialog's tag."""
    uri = "sip:55001@192.168.0.5:5060"
    for name in ('"Rossi <casa>"', '"a>b"', '"x;tag=fake"', r'"say \"<hi>\""', '"<"'):
        hdr = f"{name} <{uri}>;tag=real"
        assert sip._angle_uri(hdr) == uri, name
        assert sip._tag(hdr) == "real", name
    # Without a quoted name nothing changes, an unclosed quote included.
    assert sip._angle_uri(f"Targa <{uri}>") == uri
    assert sip._angle_uri(f'"Targa <{uri}>') == uri
    assert sip._tag(f'"Targa <{uri}>;tag=real') == "real"
    assert sip._tag(f'Tab 7" Up <{uri}>;tag=real') == "real"


def test_an_escaped_quote_in_a_display_name_does_not_join_two_contacts():
    """`\\"` inside a quoted display name does not close it (RFC 3261 25.1). Read as a
    closing quote, it left the rest of the line "inside quotes": the comma between
    two bindings no longer split them, and the first `expires=` of the merged value
    (another device's) could be taken for ours."""
    first = r'"Tab 5\" Up" <sip:60901@192.0.2.1>;expires=600'
    second = '<sip:60901@192.0.2.2>;+sip.instance="<urn:uuid:ours>";expires=120'
    assert sip._split_contacts({"_contact_all": [f"{first}, {second}"]}) == [first, second]
    # And a comma after it, still inside the name, does not split one binding in two.
    one = r'"5\", cucina" <sip:1@192.0.2.1>;expires=60'
    assert sip._split_contacts({"_contact_all": [one]}) == [one]
