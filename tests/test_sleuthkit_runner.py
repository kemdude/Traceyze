from app.services.sleuthkit_runner import SleuthKitRunner


def test_parse_mmls_output_parses_allocated_and_unallocated_partitions():
    output = """
DOS Partition Table
Offset Sector: 0
Units are in 512-byte sectors

      Slot      Start        End          Length       Description
00:  Meta       0000000000   0000000000   0000000001   Primary Table (#0)
01:  000:000    0000002048   0000409599   0000407552   NTFS / exFAT (0x07)
02:  000:001    0000409600   0000411647   0000002048   Unallocated
"""
    partitions = SleuthKitRunner.parse_mmls_output(output)

    assert len(partitions) == 3
    assert partitions[1].offset == 2048
    assert partitions[1].is_allocated is True
    assert partitions[2].is_allocated is False


def test_parse_mmls_output_ignores_malformed_lines():
    output = "not a partition line\n02: missing columns\n"
    assert SleuthKitRunner.parse_mmls_output(output) == []
