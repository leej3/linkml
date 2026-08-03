from linkml_runtime.linkml_model.meta import ClassDefinition, SlotDefinition
from linkml_runtime.utils.schemaview import SchemaView


def get_type_designator_value(sv: SchemaView, type_designator_slot: SlotDefinition, class_def: ClassDefinition) -> str:
    """
    returns the correct value for a type designator field for a given class, depending on its range
    this implements the logic described in https://github.com/linkml/linkml/issues/945:
    """
    slot_types = set(sv.type_ancestors(type_designator_slot.range))
    if "uri" in slot_types:
        return sv.get_uri(class_def, expand=True, native=False)
    elif "uriorcurie" in slot_types:
        return sv.get_uri(class_def, expand=False, native=False)
    elif "string" in slot_types:
        return class_def.name
    else:
        return sv.get_uri(class_def, expand=False, native=False)


def get_type_designator_constraint_values(
    sv: SchemaView, type_designator_slot: SlotDefinition, class_def: ClassDefinition
) -> list[str]:
    """Return strict values for constraining a type-designator slot.

    A ``uriorcurie`` designator may use the expanded class URI or any equivalent
    CURIE whose prefix is declared by the schema or its imports. Other ranges
    retain their single representation. In particular, this does not include
    the model-native URI when an explicit ``class_uri`` identifies a different
    resource.
    """
    values = [get_type_designator_value(sv, type_designator_slot, class_def)]
    slot_types = set(sv.type_ancestors(type_designator_slot.range))
    if "uriorcurie" not in slot_types:
        return values

    canonical_uri = str(sv.get_uri(class_def, expand=True, native=False))
    namespaces = sv.namespaces()
    declared_prefixes = {
        str(prefix.prefix_prefix) for schema in sv.schema_map.values() for prefix in schema.prefixes.values()
    }
    equivalent_curies: list[str] = []
    for prefix, namespace in namespaces.items():
        namespace_uri = str(namespace)
        if prefix not in declared_prefixes or not canonical_uri.startswith(namespace_uri):
            continue
        candidate = f"{prefix}:{canonical_uri.removeprefix(namespace_uri)}"
        if str(namespaces.uri_for(candidate)) == canonical_uri:
            equivalent_curies.append(candidate)

    for value in (*equivalent_curies, canonical_uri):
        if value not in values:
            values.append(value)
    return values


def get_accepted_type_designator_values(
    sv: SchemaView, type_designator_slot: SlotDefinition, class_def: ClassDefinition
) -> list[str]:
    """
    returns the accepted values for a type designator field for a given class, depending on its range
    this implements the logic described in https://github.com/linkml/linkml/issues/945:
    """
    accepted_uri_values = [
        sv.get_uri(class_def, expand=True, native=True),
        sv.get_uri(class_def, expand=True, native=False),
        sv.get_uri(class_def, expand=False, native=True),
        sv.get_uri(class_def, expand=False, native=False),
    ]
    # unique, but with order preserved (https://stackoverflow.com/a/17016257)
    accepted_uri_values = list(dict.fromkeys(accepted_uri_values))

    slot_types = set(sv.type_ancestors(type_designator_slot.range))
    uri_types = ["uri", "uriorcurie"]

    if slot_types.intersection(uri_types):
        return accepted_uri_values
    elif type_designator_slot.range == "string":
        return [class_def.name]
    else:
        return accepted_uri_values
