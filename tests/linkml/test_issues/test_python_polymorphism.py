import json
from copy import deepcopy

import pytest

from linkml.generators.pydanticgen import PydanticGenerator
from linkml.generators.pythongen import PythonGenerator
from linkml_runtime.loaders import json_loader
from linkml_runtime.utils.compile_python import compile_python

URIORCURIE_DISPATCH_SCHEMA = """
id: https://example.org/discriminator-test
name: discriminator_test
prefixes:
  ex: https://example.org/
  linkml: https://w3id.org/linkml/
default_prefix: ex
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
    class_uri: https://example.org/Association
  Outside:
    slots:
      - schema_type
      - label
    class_uri: https://example.org/Outside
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
    assert payload["members"][0]["schema_type"] == "https://example.org/Association"

    loaded = json_loader.load(payload, target_class=python_model.Record)
    assert isinstance(loaded.members[0], python_model.Association)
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

    for designator in ("ex:Association", "https://example.org/Association"):
        candidate = deepcopy(payload)
        candidate["members"][0]["schema_type"] = designator
        loaded = json_loader.load(candidate, target_class=python_model.Record)
        assert isinstance(loaded.members[0], python_model.Association)
        assert loaded.members[0].label == "preserved"

    for designator in (
        "ex:Unknown",
        "https://example.org/Unknown",
        "not a URI or CURIE",
        "https://example.org/Outside",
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
