"""
[NotifyNL] How many address lines fit in each address window under the NL letter template's "Retouradres" line.

The NL letter template (notifynl-utils' letter_pdf_nl, built on Gemeente Den Haag's Handboek Correspondentie) starts
the envelope window with "Retouradres: <the service's contact block>" in 7pt, then prints the recipient's address
in 10pt, every line 11pt (3.9mm) high. These letters are rendered the way a templated letter is printed, then
checked the way a precompiled letter is, so the limits here are the template's own.
"""

from unittest.mock import PropertyMock

import pytest
from notifications_utils.template import LetterPrintTemplate

from app.address_window_nl import parse_letter_address_window
from app.celery.tasks import _create_pdf_for_letter
from app.precompiled import sanitise_file_contents
from tests.address_window_consts_nl import PINGEN_WINDOW

RETURN_ADDRESS = "Postbus 12600, 2500 DJ Den Haag"
# the address takes up to 6 lines (PostalAddress.MAX_LINES), the last one the postcode and city
ADDRESS_LINES = [
    "Mevrouw A.B.C. van der Berg-de Vries",
    "t.a.v. Afdeling Schuldhulpverlening",
    "p/a Stichting Maatschappelijke Opvang",
    "Burgemeester van Karnebeekstraat 125 A",
    "Appartement 3, tweede verdieping",
]
POSTCODE_AND_CITY = "2289 DA Rijswijk"


def _address(line_count):
    return ADDRESS_LINES[: line_count - 1] + [POSTCODE_AND_CITY]


def _normalised(address):
    return "\n".join(address[:-1] + ["2289 DA  RIJSWIJK"])


def _templated_letter(address, *, letter_address_placement, contact_block=RETURN_ADDRESS):
    return _create_pdf_for_letter(
        task=None,
        letter_details={
            "template": {"template_type": "letter", "subject": "Onderwerp", "content": "Geachte heer, mevrouw,"},
            "values": {f"address_line_{number}": line for number, line in enumerate(address, start=1)},
            "letter_contact_block": contact_block,
            "logo_filename": None,
            "letter_address_placement": letter_address_placement,
        },
        language="english",
    ).getvalue()


def _sanitise(pdf, *, letter_address_placement, letter_address_window=None):
    return sanitise_file_contents(
        pdf,
        allow_international_letters=False,
        filename="address-lines",
        letter_address_placement=letter_address_placement,
        letter_address_window=parse_letter_address_window(letter_address_window),
    )


@pytest.mark.parametrize("letter_address_placement", ["50mm", "60mm"])
@pytest.mark.parametrize("line_count", [3, 4, 5, 6])
def test_standard_windows_fit_the_return_address_and_up_to_six_address_lines(
    client, letter_address_placement, line_count
):
    address = _address(line_count)

    result = _sanitise(
        _templated_letter(address, letter_address_placement=letter_address_placement),
        letter_address_placement=letter_address_placement,
    )

    assert result["message"] is None
    # the Retouradres line is in the window, but not part of the recipient's address
    assert result["recipient_address"] == _normalised(address)


@pytest.mark.parametrize("letter_address_placement", ["50mm", "60mm"])
def test_standard_windows_reject_a_seventh_address_line(client, mocker, letter_address_placement):
    # the template only prints address_line_1 to 6, so give it a longer address block to print
    mocker.patch.object(
        LetterPrintTemplate,
        "_address_block",
        new_callable=PropertyMock,
        return_value=[*ADDRESS_LINES, "Postbus 123", POSTCODE_AND_CITY],
    )

    result = _sanitise(
        _templated_letter([], letter_address_placement=letter_address_placement),
        letter_address_placement=letter_address_placement,
    )

    assert result["message"] == "too-many-address-lines"


@pytest.mark.parametrize("line_count", [3, 4, 5])
def test_pingen_window_fits_the_return_address_and_up_to_five_address_lines(client, line_count):
    address = _address(line_count)

    result = _sanitise(
        _templated_letter(address, letter_address_placement="60mm"),
        letter_address_placement="60mm",
        letter_address_window=PINGEN_WINDOW,
    )

    assert result["message"] is None
    assert result["recipient_address"] == _normalised(address)


def test_pingen_window_rejects_a_sixth_address_line_under_the_return_address(client):
    # the Retouradres line starts at 60.6mm, so the 7th line (the postcode and city) ends at 87.2mm: past the bottom of
    # Pingen's Address Area (85.5mm), in its Postage Area, which may hold nothing but the address
    result = _sanitise(
        _templated_letter(_address(6), letter_address_placement="60mm"),
        letter_address_placement="60mm",
        letter_address_window=PINGEN_WINDOW,
    )

    assert result["message"] == "content-outside-printable-area"
    assert result["invalid_pages"] == [1]


def test_pingen_window_fits_six_address_lines_without_a_return_address(client):
    address = _address(6)

    result = _sanitise(
        _templated_letter(address, letter_address_placement="60mm", contact_block=""),
        letter_address_placement="60mm",
        letter_address_window=PINGEN_WINDOW,
    )

    assert result["message"] is None
    assert result["recipient_address"] == _normalised(address)
