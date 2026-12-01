"""Encode single-payload, non-fragmentable RFC 9171 bundles."""

import binascii
import re
import time

import cbor2

DTN_EPOCH = 946684800
REVERSED_BITS = bytes(int(f"{value:08b}"[::-1], 2) for value in range(256))


def dtn_milliseconds():
    return int((time.time() - DTN_EPOCH) * 1000)


def endpoint(value):
    if re.fullmatch(r"dtn://(?:[A-Za-z0-9._~!$&'()*+,;=-]|%[0-9A-Fa-f]{2})+/[!-~]*", value):
        return [1, value.removeprefix("dtn:")]
    # RFC 9171 IPN scheme uses a pair of unsigned integers.
    if re.fullmatch(r"ipn:[0-9]+\.[0-9]+", value):
        numbers = list(map(int, value[4:].split(".")))
        if numbers[0] and max(numbers) < 2**64:
            return [2, numbers]
    raise ValueError(f"Invalid endpoint ID: {value}")


def crc_block(fields):
    fields = [*fields, b"\x00\x00"]
    encoded = cbor2.dumps(fields)
    # CRC-16/X-25 equals reflected CCITT with initial/final XOR of 0xffff.
    reflected = encoded.translate(REVERSED_BITS)
    crc = binascii.crc_hqx(reflected, 0xffff) ^ 0xffff
    result = crc.to_bytes(2, "little").translate(REVERSED_BITS)
    return encoded[:-2] + result


def encode(source, destination, created, sequence, lifetime, payload):
    primary = crc_block([7, 4, 1, endpoint(destination), endpoint(source), [1, 0],
                         [created, sequence], lifetime])
    block = crc_block([1, 1, 0, 1, payload])
    return b"\x9f" + primary + block + b"\xff"
