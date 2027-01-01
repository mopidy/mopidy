from collections.abc import Iterable
from typing import Any

from mopidy._lib.gi import GLib, GObject, Gst
from mopidy._lib.gst import from_gst_taglist, repr_tags, setup_proxy
from mopidy.config import ProxyConfig

PROXY_CONFIG: ProxyConfig = {
    "scheme": "https",
    "hostname": "proxy.example.com",
    "port": 3128,
    "username": "alice",
    "password": "s3cret",
}


def test_setup_proxy_sets_the_proxy_properties() -> None:
    element = Gst.ElementFactory.make("souphttpsrc")
    assert element is not None

    setup_proxy(element, PROXY_CONFIG)

    # souphttpsrc normalizes the value it is given into a URI.
    assert element.get_property("proxy") == "https://proxy.example.com:3128/"
    assert element.get_property("proxy-id") == "alice"
    assert element.get_property("proxy-pw") == "s3cret"


def test_setup_proxy_leaves_the_element_alone_without_a_hostname() -> None:
    element = Gst.ElementFactory.make("souphttpsrc")
    assert element is not None

    setup_proxy(element, {**PROXY_CONFIG, "hostname": None})

    assert element.get_property("proxy") == ""


def test_setup_proxy_ignores_elements_with_no_proxy_property() -> None:
    element = Gst.ElementFactory.make("filesrc")
    assert element is not None

    setup_proxy(element, PROXY_CONFIG)

    assert not hasattr(element.props, "proxy")


def test_repr_tags_bytes_truncated_default() -> None:
    taglist = {"foo": [b"abcdefghijkl", b"mnop", "qrstuvwxyzabc"]}

    result = repr_tags(taglist)

    assert result == "{'foo': [b'abcdefghij...', b'mnop', 'qrstuvwxyzabc']}"


def test_repr_tags_max_bytes_two() -> None:
    taglist = {"foo": [b"1234", b"5678", "abcd", 67]}

    result = repr_tags(taglist, 2)

    assert result == "{'foo': [b'12...', b'56...', 'abcd', 67]}"


def test_repr_tags_does_not_change_the_tags() -> None:
    tags = {"image": [b"0123456789abcdef"]}

    repr_tags(tags, 4)

    assert tags == {"image": [b"0123456789abcdef"]}


def make_taglist(tag: str, values: Iterable[Any]) -> Gst.TagList:
    taglist = Gst.TagList.new_empty()

    for value in values:
        if isinstance(value, GLib.Date | Gst.DateTime):
            taglist.add_value(Gst.TagMergeMode.APPEND, tag, value)
            continue

        gobject_value = GObject.Value()
        if isinstance(value, bytes):
            gobject_value.init(GObject.TYPE_STRING)  # ty: ignore[invalid-argument-type]
            gobject_value.set_string(value.decode())
        elif isinstance(value, str):
            gobject_value.init(GObject.TYPE_STRING)  # ty: ignore[invalid-argument-type]
            gobject_value.set_string(value)
        elif isinstance(value, int):
            gobject_value.init(GObject.TYPE_UINT)  # ty: ignore[invalid-argument-type]
            gobject_value.set_uint(value)
        else:
            raise TypeError
        taglist.add_value(Gst.TagMergeMode.APPEND, tag, gobject_value)

    return taglist


def test_from_gst_taglist_date_tag() -> None:
    date = GLib.Date.new_dmy(7, GLib.DateMonth.JANUARY, 2014)
    taglist = make_taglist(Gst.TAG_DATE, [date])

    result = from_gst_taglist(taglist)

    assert isinstance(result[Gst.TAG_DATE][0], str)
    assert result[Gst.TAG_DATE][0] == "2014-01-07"


def test_from_gst_taglist_date_tag_bad_value() -> None:
    date = GLib.Date.new_dmy(7, GLib.DateMonth.JANUARY, 10000)
    taglist = make_taglist(Gst.TAG_DATE, [date])

    result = from_gst_taglist(taglist)

    assert Gst.TAG_DATE not in result


def test_from_gst_taglist_date_time_tag() -> None:
    taglist = make_taglist(
        Gst.TAG_DATE_TIME,
        [Gst.DateTime.new_from_iso8601_string("2014-01-07 14:13:12")],
    )

    result = from_gst_taglist(taglist)

    assert isinstance(result[Gst.TAG_DATE_TIME][0], str)
    assert result[Gst.TAG_DATE_TIME][0] == "2014-01-07T14:13:12Z"


def test_from_gst_taglist_date_time_tag_partial() -> None:
    # GStreamer emits partial dates when the tag only has a year, or a year
    # and a month. Both must be accepted by the `date` field on our models.
    taglist = make_taglist(
        Gst.TAG_DATE_TIME,
        [Gst.DateTime.new_y(2014)],
    )
    assert from_gst_taglist(taglist)[Gst.TAG_DATE_TIME] == ["2014"]

    taglist = make_taglist(
        Gst.TAG_DATE_TIME,
        [Gst.DateTime.new_ym(2014, 1)],
    )
    assert from_gst_taglist(taglist)[Gst.TAG_DATE_TIME] == ["2014-01"]


def test_from_gst_taglist_string_tag() -> None:
    taglist = make_taglist(Gst.TAG_ARTIST, [b"ABBA", b"ACDC"])

    result = from_gst_taglist(taglist)

    assert isinstance(result[Gst.TAG_ARTIST][0], str)
    assert result[Gst.TAG_ARTIST][0] == "ABBA"
    assert isinstance(result[Gst.TAG_ARTIST][1], str)
    assert result[Gst.TAG_ARTIST][1] == "ACDC"


def test_from_gst_taglist_sample_tag() -> None:
    # Image tags carry a Gst.Sample, which is unwrapped to the raw bytes.
    buf = Gst.Buffer.new_wrapped(b"fake image data")
    value = GObject.Value()
    value.init(Gst.Sample.__gtype__)  # ty: ignore[invalid-argument-type]
    value.set_boxed(Gst.Sample.new(buf, None, None, None))
    taglist = Gst.TagList.new_empty()
    taglist.add_value(Gst.TagMergeMode.APPEND, "image", value)

    result = from_gst_taglist(taglist)

    assert result["image"] == [b"fake image data"]


def test_from_gst_taglist_integer_tag() -> None:
    taglist = make_taglist(Gst.TAG_BITRATE, [17])

    result = from_gst_taglist(taglist)

    assert result[Gst.TAG_BITRATE][0] == 17
