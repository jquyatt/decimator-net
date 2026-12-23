import unittest

from decimator_net.spi_plan import plan_sector_update


class SpiPlanTests(unittest.TestCase):
    def test_plan_reconstructs_complete_sectors(self):
        old = bytes(range(256))*32
        new = bytearray(old)
        new[9:13] = b"test"
        operations = plan_sector_update(0xa00000, old, bytes(new), 0xd7, 4096)
        flash = bytearray(old)
        enabled = False
        for op in operations:
            tx = op["tx"]
            if op["op"] == "poll-status":
                self.assertEqual((tx, op["busy_mask"]), (b"\x05", 3))
            elif op["op"] == "verify":
                address = int.from_bytes(tx[1:], "big") - 0xa00000
                self.assertEqual(flash[address:address+len(op["expected"])], op["expected"])
            elif tx == b"\x06":
                enabled = True
            else:
                self.assertTrue(enabled)
                address = int.from_bytes(tx[1:4], "big") - 0xa00000
                if tx[0] == 0xd7:
                    self.assertEqual(address % 4096, 0)
                    flash[address:address+4096] = b"\xff"*4096
                else:
                    self.assertEqual(tx[0], 2)
                    self.assertLessEqual(len(tx)-4, 256)
                    self.assertEqual(address % 256, 0)
                    for i, value in enumerate(tx[4:]):
                        flash[address+i] &= value
                enabled = False
        self.assertEqual(flash, new)
        self.assertEqual(sum(op["op"] == "verify" for op in operations), 1)
        self.assertEqual(plan_sector_update(0, old, old, 0xd7, 4096), [])

    def test_rejects_incomplete_or_unsupported_sectors(self):
        for address, size, opcode in ((1, 4096, 0xd7), (0, 4095, 0xd7),
                                      (0, 4096, 0xd8), (0x1000000, 4096, 0xd7)):
            with self.assertRaises(ValueError):
                plan_sector_update(address, bytes(size), bytes(size), opcode, 4096)
