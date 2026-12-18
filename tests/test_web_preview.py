import unittest

from web_preview import OUTPUT, asset_catalog, build_data, map_catalog, phone_board_replay, reference_catalog


class WorkbenchReplayTests(unittest.TestCase):
    def test_one_match_connects_purchase_formation_and_own_settlement(self):
        scenario = build_data()["match"]
        events = scenario["events"]
        frames = [event["observation"] for event in events]
        self.assertEqual(len({frame["game"] for frame in frames}), 1)
        self.assertEqual(frames[0]["page"], "squad")
        self.assertEqual([event["action"] for event in events if event["action"] != "wait"],
                         ["select", "confirm", "verified", "deploy", "verified", "swap", "verified",
                          "promote", "verified", "ready", "verified", "record"])
        suggestion = next(event for event in events if event["action"] == "select")
        card = suggestion["observation"]["slots"][suggestion["slot"] - 1]
        self.assertEqual(card["name"], scenario["brief"]["stages"][0]["targets"][0])
        spectator = next(event for event in events if not event["observation"]["own"])
        self.assertEqual(spectator["action"], "wait")
        self.assertNotIn("settlement", spectator)
        settlement = next(event["settlement"] for event in events if event["action"] == "record")
        self.assertEqual(settlement, {"outcome": "win", "effective_layers": {"坚守": 5, "聚合": 2},
                                      "common_layers": 2})

    def test_phone_visuals_use_recorded_sources_and_calibrated_placement(self):
        scenario = phone_board_replay()
        if not scenario:
            self.skipTest("local phone placement captures")
        events = scenario["events"]
        self.assertEqual([event["action"] for event in events], ["select", "deploy", "turn", "verified"])
        self.assertEqual([event["observation"]["game"] for event in events], ["phone-desert"] * 4)
        self.assertEqual({name for name in scenario["portraits"]}, {"褐果", "摆渡人", "角峰"})
        self.assertTrue(all((OUTPUT.parent / event["observation"]["capture"]["url"]).is_file()
                            for event in events))
        final = events[-1]["observation"]
        self.assertEqual(final["board"]["units"][0]["facing"], "east")
        self.assertEqual(final["remaining_deployments"], 7)

    def test_map_catalog_preserves_deployment_grid_and_route_coordinates(self):
        maps = map_catalog()
        if not maps:
            self.skipTest("local map research database")
        self.assertEqual(len(maps), 10)
        for board in maps:
            with self.subTest(map=board["id"]):
                self.assertTrue(board["routes"])
                for route in board["routes"]:
                    for col, row in route["cells"]:
                        self.assertIn(row, range(len(board["cells"])))
                        self.assertIn(col - board["first_col"], range(len(board["cells"][row])))
                    col, row = route["cells"][-1]
                    self.assertEqual(board["cells"][row][col - board["first_col"]], "D")

    def test_reference_catalog_links_operator_forms_to_covenant_details(self):
        catalog = reference_catalog()
        if not catalog["operators"]:
            self.skipTest("local research database")
        operator = catalog["operators"]["拜松"]
        self.assertGreaterEqual(len(operator["forms"]), 2)
        self.assertIn("坚守", operator["covenants"])
        covenant = catalog["covenants"]["坚守"]
        self.assertEqual(covenant["required"], 2)
        self.assertTrue(covenant["effects"])
        self.assertEqual(catalog["equipment"]["源石溶剂"]["tier"], 1)
        self.assertEqual(len(catalog["equipment"]["源石溶剂"]["forms"]), 2)
        self.assertEqual(catalog["strategies"]["众志合一"]["initiator"], "阿米娅")
        self.assertTrue(catalog["bosses"]["假想敌：胄"]["abilityList"])

    def test_local_asset_cache_covers_catalog_and_map_ids(self):
        assets = asset_catalog()
        catalog = reference_catalog()
        if not assets or not catalog["operators"]:
            self.skipTest("local reference image cache")
        for kind in ("operators", "equipment", "strategies", "bosses"):
            self.assertEqual(set(assets[kind]), set(catalog[kind]))
        self.assertEqual(set(assets["maps"]), {board["id"] for board in map_catalog()})
        self.assertIn("基础头像", assets["operators"]["Pith（优等生）"]["note"])
