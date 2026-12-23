"""UCP ARM panel dispatch, reconstructed from calls at 0x1006f1efc..0x1006f2ce0."""

# Values are W2 for CPA/KPA and (W2, W3, W4) for VFA.
CPA = dict(CLA=0, CLB=1, CLC=2, CPA=6, CPB=7, CPC=8, CPE=9,
           LXA=10, LXB=11, LXC=12, LXD=13)
KPA = dict(CLD=5, CLE=6, CLF=7, KPA=0, KPB=1)
VFA = dict(MQC=(4, 0, 0), MQD=(4, 2, 0), MDA=(4, 1, 0), MDB=(4, 1, 1),
           VFA=(6, 0, 0), VFB=(6, 0, 1), VLA=(12, 0, 0), VLB=(12, 0, 1),
           VPA=(16, 0, 0), VPB=(16, 0, 1), MPA=(16, 1, 0), MPB=(16, 1, 1),
           OAA=(9, 0, 0), OBA=(4, 4, 0))


def dispatch():
    return {prefix: {"family": family, "args": list(args) if family == "VFA" else [args]}
            for family, mapping in (("CPA", CPA), ("KPA", KPA), ("VFA", VFA))
            for prefix, args in mapping.items()}


def tally_targets(prefix):
    """Return the UCP menu in index order and the firmware write mask."""
    count, variant, _ = VFA[prefix]
    if (count, variant) in ((4, 1), (16, 1)):
        return (), 0
    if count == 4 and variant in (0, 2):
        return ("Border", "Tally Boxes"), 1
    return ("Border", "Outside Safe Action", "Tally Boxes"), (
        1 if (count, variant) == (4, 4) else 3
    )


def has_window_flip(prefix):
    count, variant, _ = VFA[prefix]
    return count == 4 and variant in (0, 1, 2, 4)


# VFA model flags at object offsets 0x54, 0x53 and 0x52 respectively.
VFA_TEST_PATTERN = frozenset(prefix for prefix, args in VFA.items() if args[:2] == (4, 0))
VFA_OUTPUT_3G = frozenset(
    prefix for prefix, args in VFA.items() if args[:2] not in ((4, 1), (16, 1))
)


def multiview_formats(prefix):
    """Return the UCP output format menu as (register code, label) pairs."""
    labels = (
        "480i59.94", "576i50", "1080i60", "1080i59.94", "1080i50",
        "1080psf30", "1080psf29.97", "1080psf25", "1080psf24", "1080psf23.98",
        "1080p30", "1080p29.97", "1080p25", "1080p24", "1080p23.98",
        "720p60", "720p59.94", "720p50", "720p30", "720p29.97",
        "720p25", "720p24", "720p23.98", "1080p60", "1080p59.94", "1080p50",
    )
    count, variant, _ = VFA[prefix]
    if (count, variant) in ((4, 1), (16, 1)):
        compact = labels[:5] + labels[10:]
        return [(index + (0 if index < 5 else 5 if index < 16 else 7), label)
                for index, label in enumerate(compact)]
    return list(enumerate(labels))

VFA_PANEL_TIMERS = frozenset(VFA) - {"MQC", "OAA", "OBA"}

# Literal labels populated by the stock VFA refresh at 0x1006b9dc0.
MULTIVIEW_FORMAT_LABELS = (
    "SD 720x480i59.94", "SD 720x576i50", "HD 1920x1080i60",
    "HD 1920x1080i59.94", "HD 1920x1080i50",
    "HD 1920x1080psf30", "HD 1920x1080psf29.97", "HD 1920x1080psf25",
    "HD 1920x1080psf24", "HD 1920x1080psf23.98",
    "HD 1920x1080p30", "HD 1920x1080p29.97", "HD 1920x1080p25",
    "HD 1920x1080p24", "HD 1920x1080p23.98", "HD 1280x720p60",
    "HD 1280x720p59.94", "HD 1280x720p50", "HD 1280x720p30",
    "HD 1280x720p29.97", "HD 1280x720p25", "HD 1280x720p24",
    "HD 1280x720p23.98", "3G 1920x1080p60", "3G 1920x1080p59.94",
    "3G 1920x1080p50",
)


def multiview_format_menu(prefix):
    """Return stock labels, CLI values and wire codes for the format menu."""
    full = dict(multiview_formats("MQD"))
    labels = {full[code]: label for code, label in enumerate(MULTIVIEW_FORMAT_LABELS)}
    return [{"label": labels[value], "value": value, "code": code}
            for code, value in multiview_formats(prefix)]
