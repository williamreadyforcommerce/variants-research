"""Plan determinista de operaciones PIM. Nunca ejecuta operaciones en el PIM."""
import re
from collections import defaultdict

from ..catalog import MAX_OPTIONS, digest
from ..policy import literal, normalize
from .inventory import child_indexes
from .skus import VariantSKUs, converted_sku, same_pattern
from .tables import (
    ACTION_VALUES,
    IDS,
    OPTIONS,
    REPORTED,
    SETTLED_ACTIONS,
    option_fields,
    role_columns,
    unclassified_columns,
    with_action,
)

MISSING_EVIDENCE = "Falta evidencia confirmada para las referencias existentes"


def plan_actions(frame, info, reports, *, target_slug=None, target_slugs=None, prefer=()):
    """Conserva una fila original por registro y crea filas distintas para cada alta.

    `prefer` ordena los productos que deben seguir siendo el parent de su familia.
    """
    if target_slug is not None and target_slugs is not None:
        raise ValueError("Seleccione un producto o una muestra, no ambos")
    selectors = [target_slug] if target_slug is not None else target_slugs
    return ActionPlanner(frame, info, reports, selectors, prefer or selectors or ()).build()


class ActionPlanner:
    """Asigna un destino a cada familia confirmada y traduce el resultado a acciones.

    Fases: reunir familias, elegir destinos, descartar dependencias contradictorias,
    generar filas y resumir operaciones. Cada fase solo lee lo que produjo la anterior.
    """

    def __init__(self, frame, info, reports, selectors, prefer):
        self.frame = with_action(frame)
        self.source = self.frame.to_dict("records")
        self.roles, self.groups = info["field_roles"], info["groups"]
        self.info, self.selectors, self.prefer = info, selectors, prefer
        self.by_slug = {g["slug"]: g for g in self.groups}
        self.row_group = {i: g for g in self.groups for i in g["indexes"]}
        self.ownership = defaultdict(list)  # (marca, referencia) -> filas de origen
        for group in self.groups:
            for index in child_indexes(group):
                self.ownership[(normalize(group["brand"]), self.source[index]["Part Numbers"])].append(index)
        self.families, self.invalid = {}, {}
        self.ref_families = defaultdict(set)  # (marca, referencia) -> familias que la citan
        self._collect_families(reports)
        self.selected = self._selected_families()
        if unclassified_columns(self.frame.columns, self.roles):
            self.invalid.update(dict.fromkeys(
                self.selected, "Clasifique columnas adicionales con --fields antes de reorganizar"))
        # Resultado de la generación de filas.
        self.originals = [dict(row) for row in self.source]
        self.additions = defaultdict(list)  # fila ancla -> [(fila nueva, procedencia)]
        self.group_actions, self.group_evidence = defaultdict(set), defaultdict(set)
        self.verified, self.donors = set(), set()
        self.conversions, self.updates = {}, {}  # fila de origen -> informes que lo acreditan
        self.skus = VariantSKUs(self.source)
        self.assigned_skus = {}

    def build(self):
        destinations = self._choose_destinations()
        self._prepare_skus(destinations)
        self._discard_dependents(destinations)
        valid = {key: dest for key, dest in destinations.items() if key not in self.invalid}
        for key, dest in valid.items():
            if self.families[key]["kind"] == "single":
                self._place_single(key, dest)
            else:
                self._place_family(key, dest)
        self._mark_originals(valid)
        operations = [self._operation(group, valid.keys()) for group in self.groups]
        output, lineage = self._rows()
        validate_plan(self.source, output, lineage, self.info)
        return output, lineage, operations

    def _prepare_skus(self, destinations):
        """Comprueba cada familia antes de cambiar filas; una base ambigua no genera altas."""
        pending = {}
        for key, dest in destinations.items():
            family = self.families[key]
            if family["kind"] == "single":
                continue
            anchor = self.row_group[dest["template_index"]]
            converted = dest["root_index"] is None and anchor["kind"] == "single"
            own_ref = self.source[dest["template_index"]]["Part Numbers"]
            # Solo conserva su SKU la variante que ya estaba en el parent de destino.
            refs = [ref for ref in family["variants"] if converted or not any(
                self.row_group[index] is anchor for index in self._owners(family, ref))]
            if not refs:
                continue
            try:
                rows = ([self.source[dest["template_index"]]] if converted else
                        [self.source[i] for i in child_indexes(anchor)])
                sequence = self.skus.sequence(rows, converted=converted)
                refs.sort(key=lambda ref, family=family, own=own_ref if converted else None: (
                    own is not None and ref != own, min(self._owners(family, ref), default=len(self.source)), ref))
                pending[key] = sequence, refs
            except ValueError as error:
                self.invalid[key] = str(error)
        self._discard_dependents(destinations)
        for key, (sequence, refs) in pending.items():
            if key not in self.invalid:
                self.assigned_skus.update({(key, ref): sku for ref, sku in
                                           zip(refs, self.skus.allocate(sequence, len(refs)), strict=True)})

    # --- Familias y selección -------------------------------------------------

    def _collect_families(self, reports):
        for report in reports:
            brand, key = normalize(report["brand"]), report["key"]
            if not any((brand, ref) in self.ownership for ref in report["variants"]):
                continue
            family = self.families.setdefault(key, {
                "brand": brand, "model": report["model"], "variants": {}, "reports": [],
                "kind": report.get("kind", "confirmed")})
            if normalize(family["model"]) != normalize(report["model"]):
                self.invalid[key] = "Modelos contradictorios para una familia"
            for ref, options in report["variants"].items():
                if family["variants"].setdefault(ref, options) != options:
                    self.invalid[key] = "Informes contradictorios para una referencia"
                    family["variants"][ref] = options
                self.ref_families[(brand, ref)].add(key)
            family["reports"].append(report["report"])
        for keys in self.ref_families.values():
            if len(keys) > 1:
                self.invalid.update(dict.fromkeys(keys, "Una referencia aparece en distintas familias oficiales"))

    def _selected_families(self):
        if self.selectors is None:
            return set(self.families)
        if not self.selectors or any(slug not in self.by_slug for slug in self.selectors):
            raise ValueError("El producto solicitado no existe en el inventario")
        return {key for slug in self.selectors for key in self._families_of(self.by_slug[slug])}

    def _claims(self, group, ref):
        return self.ref_families.get((normalize(group["brand"]), ref), set())

    def _families_of(self, group):
        return {key for ref in group["references"] for key in self._claims(group, ref)}

    def _owners(self, family, ref):
        return self.ownership.get((family["brand"], ref), [])

    # --- Destinos ---------------------------------------------------------------

    def _choose_destinations(self):
        destinations, used_parents = {}, set()

        def first_row(key):
            family = self.families[key]
            return min((i for ref in family["variants"] for i in self._owners(family, ref)), default=len(self.source))

        for key in sorted(self.selected, key=lambda key: (first_row(key), key)):
            if key in self.invalid:
                continue
            try:
                destinations[key] = self._destination(key, used_parents)
            except ValueError as error:
                self.invalid[key] = str(error)
                continue
            if destinations[key]["root_index"] is not None:
                used_parents.add(destinations[key]["slug"])
        return destinations

    def _destination(self, key, used_parents):
        family = self.families[key]
        owners = {i for ref in family["variants"] for i in self._owners(family, ref)}
        members = self._movable_products(family, owners)
        if family["kind"] == "single":
            index = min(owners)
            group = self.row_group[index]
            slug = group["slug"] if group["kind"] == "single" else self._provisional_slug(group, key)
            return {"slug": slug, "root_index": None, "template_index": index, "owners": owners}
        _check_options(family["variants"].values())
        preferred = next((slug for slug in self.prefer if slug in members), None)
        kinds = {kind: [g for g in map(self.by_slug.get, members) if g["kind"] == kind] for kind in ("single", "parent")}
        available = [g for g in kinds["parent"] if g["slug"] not in used_parents]
        # Un parent solo recibe la familia si todas sus referencias tienen evidencia.
        complete = [g for g in available if all(self._claims(g, ref) & self.selected for ref in g["references"])]
        if preferred and self.by_slug[preferred]["kind"] == "single":
            complete = []
        if complete:
            target = min(complete, key=lambda g: (g["slug"] != preferred,
                         -len(set(g["references"]) & family["variants"].keys()), g["indexes"][0]))
            slug, template = target["slug"], target["indexes"][0]
            root_index = template
        else:
            if available and not kinds["single"]:
                raise ValueError("Falta evidencia para referencias del parent de destino")
            root_index = None
            if kinds["single"]:
                target = min(kinds["single"], key=lambda g: (g["slug"] != preferred, g["indexes"][0]))
                slug = target["slug"]
            else:
                target = self.row_group[min(owners)]
                slug = self._provisional_slug(target, key)
            template = target["indexes"][0]
        self._check_parent_fields(members)
        return {"slug": slug, "root_index": root_index, "template_index": template, "owners": owners}

    def _movable_products(self, family, owners):
        if any(len(self._owners(family, ref)) > 1 for ref in family["variants"]):
            raise ValueError("Referencia duplicada en el export; resolver antes de trasladar")
        members = {self.row_group[i]["slug"] for i in owners}
        if any(self.by_slug[slug]["issues"] for slug in members):
            raise ValueError("Producto relacionado con estructura o identificadores ambiguos")
        if any(self.source[i]["Action"] not in SETTLED_ACTIONS
               for slug in members for i in self.by_slug[slug]["indexes"]):
            raise ValueError("Existen acciones pendientes; no se vuelve a programar este grupo")
        return members

    def _provisional_slug(self, group, key):
        slug = group["slug"] + "--vr-" + key[:8]
        if not literal(slug) or slug in self.by_slug:
            raise ValueError("Slug provisional inválido o ya existente")
        return slug

    def _check_parent_fields(self, members):
        """No colapsar campos de negocio distintos al reunir productos."""
        for column in role_columns(self.roles, "parent"):
            values = {self.source[self.by_slug[slug]["indexes"][0]][column] for slug in members}
            if len(values - {""}) > 1:
                raise ValueError("Campos de parent incompatibles entre productos relacionados")

    def _discard_dependents(self, destinations):
        """Si un parent depende de una familia contradictoria, tampoco se reorganiza parcialmente."""
        changed = True
        while changed:
            changed = False
            for key, dest in destinations.items():
                if key in self.invalid or dest["root_index"] is None:
                    continue
                group = self.row_group[dest["root_index"]]
                claims = [self._claims(group, ref) for ref in group["references"]]
                if any(keys and keys <= self.invalid.keys() for keys in claims):
                    self.invalid[key] = "La reorganización depende de evidencia contradictoria"
                    changed = True

    # --- Filas --------------------------------------------------------------------

    def _add(self, anchor_group, row, **origin):
        """Las altas se insertan debajo de la última fila del producto ancla."""
        row["Action"] = "New Product"
        self.additions[max(anchor_group["indexes"])].append((row, {"source_index": None, **origin}))

    def _retire(self, index):
        self.originals[index]["Action"] = "Delete"
        self.donors.add(self.row_group[index]["slug"])

    def _place_single(self, key, dest):
        family, index = self.families[key], dest["template_index"]
        group = self.row_group[index]
        self.verified.add(index)
        self.group_evidence[group["slug"]].update(family["reports"])
        self.group_actions[group["slug"]].add("single")
        if group["kind"] != "single":
            row = {**self.source[index], "Slug": dest["slug"], "Title": family["model"],
                   "Brands": group["brand"], **option_fields([])}
            self._add(group, row, copied_from_index=index, role="new_single")
            self._retire(index)

    def _place_family(self, key, dest):
        family = self.families[key]
        anchor = self.row_group[dest["template_index"]]
        if dest["root_index"] is None:
            self._create_root(family, dest, anchor)
        else:
            self.verified.add(dest["root_index"])
        template_ref = self.source[dest["template_index"]]["Part Numbers"]
        converted = dest["template_index"] in self.conversions

        def position(ref):
            # Al convertir un single, su propia referencia es siempre la primera hija.
            return converted and ref != template_ref, min(self._owners(family, ref), default=len(self.source))

        for ref in sorted(family["variants"], key=position):
            self._place_variant(family, ref, dest["slug"], anchor, self.assigned_skus.get((key, ref)))
        self.group_actions[anchor["slug"]].add("family")
        self.verified |= dest["owners"]

    def _create_root(self, family, dest, anchor):
        index = dest["template_index"]
        root = {**self.source[index], "Slug": dest["slug"], "Brands": anchor["brand"], **option_fields([])}
        root.update(dict.fromkeys([*IDS, *role_columns(self.roles, "retail")], ""))
        if anchor["kind"] == "single":
            # La fila single pasa a parent. Solo los demás singles absorbidos
            # conservan su fila de origen con Delete.
            root["Action"] = "Re-Create"
            root["Title"] = _family_title(self.source[index], family)
            self.originals[index] = root
            self.conversions[index] = sorted(set(family["reports"]))
        else:
            root["Title"] = family["model"]
            self._add(anchor, root, template_index=index, role="new_parent")

    def _place_variant(self, family, ref, slug, anchor, sku=None):
        options = family["variants"][ref]
        index = next(iter(self._owners(family, ref)), None)
        old = self.source[index] if index is not None else None
        child = {**(old or dict.fromkeys(self.frame.columns, "")), "Slug": slug, "Part Numbers": ref,
                 **option_fields(options)}
        if index is not None:
            self.group_evidence[self.row_group[index]["slug"]].update(family["reports"])
            if (self.row_group[index]["kind"] == "parent" and old["Slug"] == slug
                    and all(old[c] == child[c] for c in OPTIONS)):
                return  # La hija ya es correcta; se conserva con No Change.
            if self.row_group[index]["kind"] == "parent" and old["Slug"] == slug:
                self._update_child(index, options, family)
                return
        child.update(dict.fromkeys(["Brands", *role_columns(self.roles, "parent")], ""))
        child["Title"] = _variant_title(options)
        if sku is not None:
            child["SKU"] = sku
        self._add(anchor, child, copied_from_index=index, role="new_child")
        if index is not None and index not in self.conversions:
            self._retire(index)
            self.group_actions[self.row_group[index]["slug"]].add("transfer_or_replace")

    def _update_child(self, index, options, family):
        """La variante sigue en su parent: se corrige en su propia fila, sin Delete."""
        self.originals[index].update(option_fields(options), Title=_variant_title(options), Action="New Product")
        self.updates[index] = sorted(set(family["reports"]))
        slug = self.row_group[index]["slug"]
        self.donors.add(slug)  # El parent se recrea con la hija actualizada.
        self.group_actions[slug].add("update")

    def _mark_originals(self, valid):
        for index in self.verified - self.conversions.keys() - self.updates.keys():
            if self.originals[index]["Action"] != "Delete":
                self.originals[index]["Action"] = "No Change"
        kept_roots = {dest["root_index"] for dest in valid.values()}
        for slug in self.donors:
            group = self.by_slug[slug]
            if group["kind"] == "parent":
                root_index = group["indexes"][0]
                keeps_children = any(self.originals[i]["Action"] != "Delete" for i in child_indexes(group))
                self.originals[root_index]["Action"] = (
                    "Re-Create" if keeps_children or root_index in kept_roots else "Delete")

    def _rows(self):
        output, lineage = [], []
        for index, row in enumerate(self.originals):
            output.append(row)
            role = ("converted_parent" if index in self.conversions
                    else "updated_child" if index in self.updates else "original")
            lineage.append({"source_index": index, "role": role,
                            "conversion_evidence": self.conversions.get(index) or self.updates.get(index, []),
                            "before": self.source[index], "after": row})
            for new, origin in self.additions[index]:
                output.append(new)
                lineage.append({**origin, "before": None, "after": new})
        return output, lineage

    # --- Resumen --------------------------------------------------------------------

    def _operation(self, group, valid):
        slug, keys = group["slug"], self._families_of(group)
        actions = self.group_actions[slug]
        covered = all(self._claims(group, ref) & valid for ref in group["references"])
        proposed = bool(keys & valid or actions)
        operation = {"slug": slug, "status": "proposed" if proposed else "review",
                     "source_rows": group["source_rows"], "fully_researched": covered,
                     "evidence": sorted(self.group_evidence[slug])}
        if not proposed:
            problems = group["issues"] or sorted({self.invalid[k] for k in keys & self.invalid.keys()})
            operation["reason"] = "; ".join(problems or [MISSING_EVIDENCE])
            return operation
        if group["kind"] == "single":
            alone = actions == {"single"}
            operation["kind"] = "no_change" if alone else "split" if len(keys & valid) > 1 else "convert"
        else:
            operation["kind"] = "split" if len(keys & valid) > 1 else "extend_or_correct"
        if not covered:
            operation["reason"] = "Traslado acreditado; quedan referencias existentes pendientes de investigación"
        return operation


def _variant_title(options):
    return " / ".join(value for _, value in options)


def _words(text):
    return " " + " ".join(re.findall(r"\w+", normalize(text))) + " "


def branded(brand, model):
    """Título con la forma Marca - nombre oficial, sin repetir la marca."""
    return model if _words(model).startswith(_words(brand)) else f"{brand} - {model}"


def _family_title(row, family):
    """Nombre oficial de la familia si el título del single solo describe una de sus variantes.

    Es específico cuando contiene su referencia o un valor que distingue a las variantes.
    Un título general se conserva.
    """
    title, ref = _words(row["Title"]), row["Part Numbers"]
    shared = set.intersection(*({value for _, value in options} for options in family["variants"].values()))
    specific = [ref, *(value for _, value in family["variants"][ref] if value not in shared)]
    if not any(_words(text) in title for text in specific if _words(text).strip()):
        return row["Title"]
    official = branded(row["Brands"], family["model"])
    return official if literal(official) else row["Title"]


def _check_options(variants):
    names, combinations = None, set()
    for options in variants:
        if len(options) > MAX_OPTIONS:
            raise ValueError(f"La familia oficial tiene {len(options)} opciones ({', '.join(name for name, _ in options)}). "
                             f"La IA debe unirlas en {MAX_OPTIONS} sin perder valores ni variantes.")
        fields = tuple(normalize(name) for name, _ in options)
        combination = tuple(normalize(value) for _, value in options)
        if (not 1 <= len(options) <= MAX_OPTIONS or (names is not None and fields != names)
                or combination in combinations):
            raise ValueError("Opciones incompatibles o combinaciones repetidas")
        names = fields
        combinations.add(combination)


# --- Invariantes del plan ---------------------------------------------------------


def validate_plan(source, output, lineage, info):
    """No es posible exportar borrados sin sus filas originales y altas correspondientes."""
    roles = info.get("field_roles", {})
    originals = _check_originals(source, output, lineage, roles)
    new_rows = [row for row, origin in zip(output, lineage, strict=True) if origin.get("source_index") is None]
    _check_deletes(source, originals, new_rows)
    converted, updated = ({origin["source_index"] for origin in lineage if origin.get("role") == role}
                          for role in ("converted_parent", "updated_child"))
    new_rows += [originals[index] for index in updated]
    _check_new_variants(output, new_rows)
    groups = {i: group for group in info["groups"] for i in group["indexes"]}
    for index, row in originals.items():
        group = groups.get(index)
        if group is None:
            continue
        if index in updated and index not in child_indexes(group)[group["kind"] == "single":]:
            raise ValueError("Solo se actualiza en su fila una variante de un parent existente")
        if row["Action"] == "Re-Create":
            if index in converted:
                _check_conversion(index, source, output, lineage, group, roles)
            elif group["kind"] != "parent" or index != group["indexes"][0]:
                raise ValueError("Re-Create solo se permite en un parent existente")
            if not any(r["Slug"] == row["Slug"] and r["Part Numbers"] and r["Action"] != "Delete" for r in output):
                raise ValueError("Un parent sin hijas de destino debe llevar Delete")
        elif row["Action"] == "Delete" and group["kind"] == "parent" and index == group["indexes"][0]:
            if any(originals[i]["Action"] != "Delete" for i in child_indexes(group)):
                raise ValueError("No se puede eliminar un parent que conserva hijas")
    _check_moved_skus(source, output, lineage)
    _check_active_identifiers(output, new_rows)


def _check_originals(source, output, lineage, roles):
    """Cada fila de origen aparece una vez y solo cambia Action, salvo conversión o actualización."""
    originals = {}
    movable = [*IDS, *OPTIONS, *role_columns(roles, "retail")]
    for row, origin in zip(output, lineage, strict=True):
        if row["Action"] not in ACTION_VALUES:
            raise ValueError("Action inválida en la propuesta")
        index = origin.get("source_index")
        if index is None:
            if row["Action"] != "New Product":
                raise ValueError("Toda fila creada debe tener Action New Product")
            continue
        if index in originals or not 0 <= index < len(source):
            raise ValueError("Cada fila original debe conservarse exactamente una vez")
        originals[index] = row
        if origin.get("role") == "converted_parent":
            expected = {**source[index], **dict.fromkeys(movable, ""), "Action": "Re-Create"}
            if (_without(row, *REPORTED, "Title") != _without(expected, *REPORTED, "Title")
                    or not literal(row["Title"]) or not origin.get("conversion_evidence")):
                raise ValueError("Conversión single a parent inválida o sin evidencia")
        elif origin.get("role") == "updated_child":
            editable = ["Action", *REPORTED, "Title", *OPTIONS]
            if (_without(row, *editable) != _without(source[index], *editable) or row["Action"] != "New Product"
                    or not origin.get("conversion_evidence")):
                raise ValueError("Una fila original actualizada solo puede cambiar título y opciones, con evidencia")
        elif origin.get("role") == "updated_parent":
            review = origin.get("title_review", {})
            data = review.get("data", {})
            if (_without(row, "Action", "Title", *REPORTED) != _without(source[index], "Action", "Title", *REPORTED)
                    or row["Action"] != "Re-Create" or review.get("facts") != digest(data)
                    or row["Title"] not in data.get("candidates", [])):
                raise ValueError("Un parent revisado solo puede cambiar su título con evidencia")
        elif any(row[column] != value for column, value in _without(source[index], "Action", *REPORTED).items()):
            raise ValueError("Una fila original fue modificada; solo puede cambiar Action")
    if len(originals) != len(source):
        raise ValueError("Cada fila original debe conservarse exactamente una vez")
    return originals


def _without(row, *columns):
    return {k: v for k, v in row.items() if k not in columns}


def _check_deletes(source, originals, new_rows):
    created = {row["Part Numbers"] for row in new_rows}
    for index, row in originals.items():
        ref = source[index]["Part Numbers"]
        # Una orden Delete que ya venía en el archivo no la inventó el programa.
        if row["Action"] == "Delete" and ref and ref not in created and source[index].get("Action") != "Delete":
            raise ValueError("Se programó Delete sin una fila nueva de destino")


def _check_new_variants(output, new_rows):
    """Los duplicados intencionales son únicamente Delete + New Product, nunca dos altas activas."""
    variants = [(row["Slug"], row["Part Numbers"]) for row in new_rows if row["Part Numbers"]]
    if len(set(variants)) != len(variants):
        raise ValueError("Referencia nueva duplicada en el destino")
    roots = defaultdict(int)
    for row in output:
        if row["Action"] != "Delete" and row["Brands"] and not row["Part Numbers"] and not row["SKU"]:
            roots[row["Slug"]] += 1
    if any(row["Part Numbers"] and not row["Brands"] and roots[row["Slug"]] != 1 for row in new_rows):
        raise ValueError("Una variante nueva debe tener un único parent activo")


def _check_conversion(index, source, output, lineage, group, roles):
    """Conserva el core en la primera hija, con la sustitución SKU APL aprobada."""
    if group["kind"] != "single" or index != group["indexes"][0]:
        raise ValueError("Solo se puede convertir la fila de un single")
    position = next(i for i, origin in enumerate(lineage) if origin.get("source_index") == index)
    slug = output[position]["Slug"]
    copies = [i for i, origin in enumerate(lineage)
              if origin.get("copied_from_index") == index and output[i]["Action"] == "New Product"]
    specific = [*IDS[1:], *role_columns(roles, "retail")]
    if (len(copies) != 1 or output[copies[0]]["Slug"] != slug or output[copies[0]]["Brands"]
            or any(output[copies[0]][column] != source[index][column] for column in specific)
            or not converted_sku(source[index]["SKU"], output[copies[0]]["SKU"])):
        raise ValueError("Los datos core del single deben conservarse en una única hija nueva")
    siblings = sum(1 for row, origin in zip(output, lineage, strict=True)
                   if origin.get("source_index") is None and row["Slug"] == slug and row["Part Numbers"])
    if copies[0] != position + 1 or siblings < 2:
        raise ValueError("La primera hija debe ser el single original y deben existir al menos dos variantes")


def _check_moved_skus(source, output, lineage):
    """Una variante traída de otro producto sigue el patrón SKU del parent que la recibe."""
    destinations = {row["Slug"] for row in source}
    for row, origin in zip(output, lineage, strict=True):
        index = origin.get("copied_from_index")
        if (origin.get("role") != "new_child" or index is None or source[index]["Slug"] == row["Slug"]
                or row["Slug"] not in destinations):
            continue
        siblings = [other["SKU"] for other in output
                    if other["Slug"] == row["Slug"] and other["Part Numbers"] and other["Action"] != "Delete"]
        if row["SKU"] == source[index]["SKU"] or not same_pattern(siblings):
            raise ValueError("Una variante trasladada debe seguir el SKU de su parent de destino")


def _check_active_identifiers(output, new_rows):
    brands = {r["Slug"]: normalize(r["Brands"]) for r in output if r["Brands"] and r["Action"] != "Delete"}
    active, new_ids = defaultdict(list), {id(row) for row in new_rows}
    for row in output:
        if row["Action"] == "Delete":
            continue
        if row["Part Numbers"]:
            active[("ref", brands.get(row["Slug"], ""), row["Part Numbers"])].append(row)
        if row["SKU"]:
            active[("sku", row["SKU"])].append(row)
    if any(len(rows) > 1 and any(id(row) in new_ids for row in rows) for rows in active.values()):
        raise ValueError("Un alta duplica una referencia o SKU que sigue activo")
