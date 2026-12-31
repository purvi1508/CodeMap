from unittest import TestCase
from unittest.mock import patch
from src.ai import component_model as cm, component_hierarchy as ch
from src.ai.package_roles import package_view
from src.ai.system_profiler import classify_system
from src.ai.focus_maps import operation_map, captions
from test_component_hierarchy import large_fixture, valid_reply


def sample():
    e, p = large_fixture()
    for i, name in enumerate(["__init__", "core", "budget", "stats", "parser", "repl"]):
        mid = "src.demo" + ("." + name if i else "")
        file = "src/demo/" + name + ".py"
        e["modules"].append(dict(id=mid, file=file, function_ids=[mid], class_ids=[]))
        e["functions"].append(dict(id=mid, module=mid, name=name, qualified_name=name,
                                   summary={"purpose": "Purpose of " + name}, source={"file":file}))
        if i:
            e["call_sites"].append(dict(caller_id=prev, callee_id=mid, source={"file":last},
                                        status="resolved_static_candidate"))
        prev, last = mid, file
    return e,p


class PackageTests(TestCase):
    def test_connected_package_split(self):
        e,p = sample()
        units = cm.module_groups(e,p)
        self.assertEqual(sum("src.demo" in g["module_ids"][0] for g in units),6)
        self.assertCountEqual([m["id"] for m in e["modules"]], [m for g in units for m in g["module_ids"]])

    def test_internal_edge_retained(self):
        e,_ = sample()
        view = package_view(e,"src.demo.core")
        self.assertEqual(len(view["nodes"]),5)
        self.assertEqual(sum(len(n["details"]["internal"]) for n in view["nodes"]),1)
        self.assertEqual(sum(len(x["details"]["observations"]) for x in view["edges"]),4)

    def test_library_requires_auxiliary_guards(self):
        e,_ = sample()
        e["entry_points"] = [{"kind":"main_guard","source":{"file":"examples/cli.py"}}]
        self.assertIn("library",classify_system(e,[])[0]["label"])
        e["entry_points"][0]["source"]["file"]="src/demo/cli.py"
        self.assertNotIn("library",classify_system(e,[])[0]["label"])

    def test_saved_captions_do_not_request(self):
        e,_ = sample()
        with patch("src.ai.focus_maps.request_captions") as req:
            self.assertEqual(captions(e, "src.demo.core", False)["requests"], 0)
            req.assert_not_called()
        view = operation_map(e, {"focal_function_id":"src.demo.core"})
        self.assertTrue(all(n["details"]["caption_source"]=="saved_summary" for n in view["nodes"]))

    def test_bad_role_repair_preserves_ownership(self):
        e,p = large_fixture()
        def reply(*args):
            value = valid_reply(*args)
            next(c for c in value["components"] if c["role"] != "packaging")["role"]="packaging"
            return value
        with patch.object(ch,"limits",return_value=(12000,3000,0,1)), patch.object(ch,"estimate",return_value=50), \
             patch.object(ch,"make_client"), patch.object(ch,"request",side_effect=reply):
            model = cm.build_component_model(e,p)
        self.assertEqual(model["grouping"]["hierarchy"]["requests"][0]["corrected_roles"],1)
        self.assertEqual(model["coverage"]["assigned_modules"],44)
