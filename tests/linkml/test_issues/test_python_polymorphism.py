import json
from copy import deepcopy
from pathlib import Path

import pytest

from linkml.generators.pydanticgen import PydanticGenerator
from linkml.generators.pythongen import PythonGenerator
from linkml_runtime.dumpers import json_dumper
from linkml_runtime.loaders import json_loader
from linkml_runtime.utils.compile_python import compile_python

URIORCURIE_DISPATCH_SCHEMA = """
id: https://example.org/model
name: discriminator_test
prefixes:
  model: https://example.org/model/
  canonical: https://canonical.example/
  alias: https://canonical.example/
  linkml: https://w3id.org/linkml/
default_prefix: model
imports:
  - linkml:types
slots:
  schema_type:
    range: uriorcurie
    designates_type: true
  label:
    range: string
  members:
    range: Thing
    multivalued: true
    inlined: true
    inlined_as_list: true
classes:
  Record:
    slots:
      - members
  Thing:
    slots:
      - schema_type
      - label
  Association:
    is_a: Thing
    class_uri: https://canonical.example/Association
  Outside:
    slots:
      - schema_type
      - label
    class_uri: https://canonical.example/Outside
"""

UNCOMPACTABLE_URI_DISPATCH_SCHEMA = """
id: https://example.org/no-prefix-model
name: no_prefix_discriminator_test
prefixes:
  model: https://example.org/model/
  linkml: https://w3id.org/linkml/
default_prefix: model
imports:
  - linkml:types
slots:
  schema_type:
    range: uriorcurie
    designates_type: true
  label:
    range: string
  members:
    range: Thing
    multivalued: true
    inlined: true
    inlined_as_list: true
classes:
  Record:
    slots:
      - members
  Thing:
    slots:
      - schema_type
      - label
  Association:
    is_a: Thing
    class_uri: https://no-prefix.invalid/Association
"""


def test_pythongenerator_loads_poly(schema_str, data_str):
    gen = PythonGenerator(schema_str)
    output = gen.serialize()
    print(output)
    mod = compile_python(output, "testschema")
    json_data = json.loads(data_str)
    print(json_data)
    cont = mod.Container(**json_data)
    assert 1 == len([x for x in cont.things if type(x) is mod.Person])
    assert 1 == len([x for x in cont.things if type(x) is mod.Organisation])


def test_type_hierarchy(type_hierarchy_schema_str):
    gen_range_not_specified = PythonGenerator(type_hierarchy_schema_str)
    output = gen_range_not_specified.serialize()
    mod = compile_python(output, "testschema")
    _ = mod.Person(id=1)
    # TODO: support URI vs CURIE polymorphism
    # _ = mod.Person(id=2,category='http://example.org/Person')
    _ = mod.Person(id=3, category="x:Person")
    pytest.raises(ValueError, lambda: mod.Person(id=4, category="x:NamedThing"))


def test_class_instantiation_without_designator(schema_str):
    gen = PythonGenerator(schema_str)
    output = gen.serialize()
    mod = compile_python(output, "testschema")
    person = mod.Person(height=80, full_name="Frank", id=1)
    organisation = mod.Organisation(number_of_employees=70, id=2)
    named = mod.NamedThing(full_name="banana", id=3)
    assert person.height == 80
    assert organisation.number_of_employees == 70
    assert type(named) is mod.NamedThing
    assert named.thingtype == "x:NamedThing"
    # TODO
    # assert person.thingtype == "http://testbreaker/not-the-uri-you-expect"
    assert organisation.thingtype == "x:Organisation"
    forProfit = mod.Organisation(id=5, number_of_employees=1, thingtype="x:ForProfit")
    assert isinstance(forProfit, mod.ForProfit)
    # TODO
    # forProfit = mod.Organisation(id=5, number_of_employees=1, thingtype="http://example.org/ForProfit")
    # assert isinstance(forProfit, mod.ForProfit)


def test_type_designator_ranges(schema_str):
    gen = PythonGenerator(schema_str)
    output = gen.serialize()
    mod = compile_python(output, "testschema")
    forProfit = mod.Organisation(id=5, number_of_employees=1, thingtype="x:ForProfit")
    assert isinstance(forProfit, mod.ForProfit)
    # TODO
    # forProfit = mod.Organisation(id=5, number_of_employees=1, thingtype="http://example.org/ForProfit")
    # assert isinstance(forProfit, mod.ForProfit)
    # gen = PythonGenerator(schema_str)
    # output = gen.serialize()
    # mod = compile_python(output, "testschema")
    # forProfit = mod.Organisation(id=5, number_of_employees=1, thingtype="ForProfit")
    # assert isinstance(forProfit, mod.ForProfit)


def test_uriorcurie_full_uri_round_trips_between_generated_models():
    """A Pydantic full-URI designator dispatches in the Python model."""
    pydantic_model = PydanticGenerator(URIORCURIE_DISPATCH_SCHEMA).compile_module()
    python_model = PythonGenerator(URIORCURIE_DISPATCH_SCHEMA).compile_module()
    record = pydantic_model.Record(members=[pydantic_model.Association(label="preserved")])

    payload = record.model_dump(mode="json", exclude_none=True)
    assert payload["members"][0]["schema_type"] == "https://canonical.example/Association"

    loaded = json_loader.load(payload, target_class=python_model.Record)
    assert isinstance(loaded.members[0], python_model.Association)
    assert loaded.members[0].schema_type == "canonical:Association"
    assert loaded.members[0].label == "preserved"


def test_uriorcurie_dispatch_accepts_only_known_subclasses():
    """Equivalent canonical forms load, while invalid designators fail."""
    python_model = PythonGenerator(URIORCURIE_DISPATCH_SCHEMA).compile_module()
    payload = {
        "members": [
            {
                "schema_type": "https://example.org/Association",
                "label": "preserved",
            }
        ]
    }

    for designator in (
        "canonical:Association",
        "alias:Association",
        "https://canonical.example/Association",
    ):
        candidate = deepcopy(payload)
        candidate["members"][0]["schema_type"] = designator
        loaded = json_loader.load(candidate, target_class=python_model.Record)
        assert isinstance(loaded.members[0], python_model.Association)
        assert loaded.members[0].schema_type == "canonical:Association"
        assert loaded.members[0].label == "preserved"

    for designator in (
        "model:Association",
        "https://example.org/model/Association",
        "canonical:Unknown",
        "alias:Unknown",
        "unknown:Association",
        "not a URI or CURIE",
        "canonical:Outside",
        "https://canonical.example/Outside",
    ):
        candidate = deepcopy(payload)
        candidate["members"][0]["schema_type"] = designator
        with pytest.raises(ValueError, match="Wrong type designator value"):
            json_loader.load(candidate, target_class=python_model.Record)


def test_uriorcurie_dispatch_preserves_omitted_designator_fallback():
    python_model = PythonGenerator(URIORCURIE_DISPATCH_SCHEMA).compile_module()
    loaded = json_loader.load({"members": [{"label": "base"}]}, target_class=python_model.Record)

    assert type(loaded.members[0]) is python_model.Thing
    assert loaded.members[0].label == "base"


def test_uriorcurie_dispatch_resolves_prefix_declared_by_import(tmp_path: Path):
    """Equivalent CURIE prefixes declared by imported schemas participate in dispatch."""
    (tmp_path / "imported_prefixes.yaml").write_text(
        """
id: https://example.org/imported-prefixes
name: imported_prefixes
prefixes:
  imported_alias: https://canonical.example/
""",
        encoding="utf-8",
    )
    schema_path = tmp_path / "schema.yaml"
    schema_path.write_text(
        URIORCURIE_DISPATCH_SCHEMA.replace(
            "  - linkml:types",
            "  - imported_prefixes\n  - linkml:types",
        ),
        encoding="utf-8",
    )
    python_model = PythonGenerator(schema_path).compile_module()

    loaded = json_loader.load(
        {"members": [{"schema_type": "imported_alias:Association"}]},
        target_class=python_model.Record,
    )

    assert isinstance(loaded.members[0], python_model.Association)
    assert loaded.members[0].schema_type == python_model.Association.class_class_curie


def test_uriorcurie_uncompactable_full_uri_survives_load_and_serialization():
    """A canonical URI with no declared prefix never degrades to the string ``None``."""
    pydantic_model = PydanticGenerator(UNCOMPACTABLE_URI_DISPATCH_SCHEMA).compile_module()
    python_model = PythonGenerator(UNCOMPACTABLE_URI_DISPATCH_SCHEMA).compile_module()
    record = pydantic_model.Record(members=[pydantic_model.Association(label="preserved")])

    payload = record.model_dump(mode="json", exclude_none=True)
    expected_designator = "https://no-prefix.invalid/Association"
    assert payload["members"][0]["schema_type"] == expected_designator

    loaded = json_loader.load(payload, target_class=python_model.Record)
    assert isinstance(loaded.members[0], python_model.Association)
    assert loaded.members[0].schema_type == expected_designator
    assert json.loads(json_dumper.dumps(loaded))["members"][0]["schema_type"] == expected_designator
    assert python_model.Association().schema_type == expected_designator
