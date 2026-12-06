"""Print formats: the largest diagnostic plates are deliberately wide; most figures are column-native."""

WIDE=frozenset('P02 P04 P05 P08 P10 S04 M04 P14 P17 P19 S08 P24 P32 P35 P36 B01'.split())


def column_width(fig):
    return fig.ident not in WIDE
