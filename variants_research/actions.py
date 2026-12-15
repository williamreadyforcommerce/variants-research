"""Contrato determinista de operaciones PIM. Nunca ejecuta operaciones en el PIM."""
from collections import defaultdict

from .policy import literal, normalize

ACTION_VALUES = {"", "New Product", "Delete", "No Change", "Re-Create"}


def with_action(frame):
    frame = frame.copy()
    if "Action" not in frame.columns:
        frame["Action"] = ""
    if any(value not in ACTION_VALUES for value in frame["Action"]):
        raise ValueError("Action solo admite New Product, Delete, No Change, Re-Create o vacío pendiente")
    return frame


def plan_actions(frame, info, reports, *, target_slug=None, target_slugs=None):
    """Conserva una fila original por registro y crea filas distintas para cada alta."""
    from .families import COLUMNS, IDS, OPTIONS

    frame = with_action(frame)
    source = frame.to_dict("records")
    groups = info["groups"]
    by_slug = {g["slug"]: g for g in groups}
    row_group = {i: g for g in groups for i in g["indexes"]}
    ownership = defaultdict(list)
    for group in groups:
        indexes = group["indexes"] if group["kind"] == "single" else group["indexes"][1:]
        for index in indexes:
            ownership[(normalize(group["brand"]), source[index]["Part Numbers"])].append(index)
    families, invalid, ref_families = {}, {}, defaultdict(set)
    for report in reports:
        brand = normalize(report["brand"])
        if not any((brand, ref) in ownership for ref in report["variants"]):
            continue
        key = report["key"]
        family = families.setdefault(key, {"key": key, "brand": brand, "model": report["model"],
                                          "variants": {}, "reports": [], "kind": report.get("kind", "confirmed")})
        if normalize(family["model"]) != normalize(report["model"]):
            invalid[key] = "Modelos contradictorios para una familia"
        for ref, options in report["variants"].items():
            if ref in family["variants"] and family["variants"][ref] != options:
                invalid[key] = "Informes contradictorios para una referencia"
            family["variants"][ref] = options
            ref_families[(brand, ref)].add(key)
        family["reports"].append(report["report"])
    for keys in ref_families.values():
        if len(keys) > 1:
            for key in keys:
                invalid[key] = "Una referencia aparece en distintas familias oficiales"
    selected = set(families)
    selectors = [target_slug] if target_slug is not None else target_slugs
    if target_slug is not None and target_slugs is not None:
        raise ValueError("Seleccione un producto o una muestra, no ambos")
    if selectors is not None:
        if not selectors or any(slug not in by_slug for slug in selectors):
            raise ValueError("El producto solicitado no existe en el inventario")
        selected = {key for slug in selectors for ref in by_slug[slug]["references"]
                    for key in ref_families[(normalize(by_slug[slug]["brand"]), ref)]}
    if set(frame.columns) - set(COLUMNS) - {"Status"} != set(info["field_roles"]):
        invalid.update({key: "Clasifique columnas adicionales con --fields antes de reorganizar" for key in selected})
    destinations, used_roots = {}, set()
    ordered = sorted(selected, key=lambda key: min((i for ref in families[key]["variants"]
                      for i in ownership[(families[key]["brand"], ref)]), default=len(source)))
    for key in ordered:
        family = families[key]
        if key in invalid:
            continue
        try:
            owners = {i for ref in family["variants"] for i in ownership[(family["brand"], ref)]}
            if not owners:
                raise ValueError("Familia sin referencia de origen")
            if any(len(ownership[(family["brand"], ref)]) > 1 for ref in family["variants"]):
                raise ValueError("Referencia duplicada en el export; resolver antes de trasladar")
            members = {row_group[i]["slug"] for i in owners}
            preferred_slug = next((slug for slug in selectors or [] if slug in members), None)
            if any(by_slug[slug]["issues"] for slug in members):
                raise ValueError("Producto relacionado con estructura o identificadores ambiguos")
            if any(source[i]["Action"] not in {"", "No Change"}
                   for slug in members for i in by_slug[slug]["indexes"]):
                raise ValueError("Existen acciones pendientes; no se vuelve a programar este grupo")
            if family["kind"] == "single":
                index = min(owners)
                group = row_group[index]
                slug = group["slug"] if group["kind"] == "single" else group["slug"] + "--vr-" + key[:8]
                if not literal(slug) or (group["kind"] != "single" and slug in by_slug):
                    raise ValueError("Slug provisional inválido o ya existente")
                destinations[key] = {"slug": slug, "root_index": None, "template_index": index, "owners": owners}
                continue
            names, combinations = None, set()
            for options in family["variants"].values():
                fields = tuple(normalize(name) for name, _ in options)
                combo = tuple(normalize(value) for _, value in options)
                if (not 1 <= len(options) <= 3 or (names is not None and fields != names)
                        or combo in combinations):
                    raise ValueError("Opciones incompatibles o combinaciones repetidas")
                names = fields
                combinations.add(combo)
            parents = [by_slug[slug] for slug in members if by_slug[slug]["kind"] == "parent"
                       and slug not in used_roots]
            incomplete_parents = bool(parents)
            parents = [g for g in parents if all(ref_families[(family["brand"], ref)] & selected
                                                 for ref in g["references"])]
            if preferred_slug in by_slug and by_slug[preferred_slug]["kind"] == "single":
                parents = []
            parents.sort(key=lambda g: (g["slug"] != preferred_slug,
                         -len(set(g["references"]) & family["variants"].keys()), g["indexes"][0]))
            if parents:
                destination = parents[0]
                # Una familia propia incompleta no se presenta como investigada.
                if any(not (ref_families[(family["brand"], ref)] & selected)
                       for ref in destination["references"]):
                    raise ValueError("Falta evidencia para referencias del parent de destino")
                slug = destination["slug"]
                template = destination["indexes"][0]
                root_index = template
            else:
                singles = sorted((by_slug[slug] for slug in members if by_slug[slug]["kind"] == "single"),
                                 key=lambda g: (g["slug"] != preferred_slug, g["indexes"][0]))
                if incomplete_parents and not singles:
                    raise ValueError("Falta evidencia para referencias del parent de destino")
                first = singles[0] if singles else row_group[min(owners)]
                template = first["indexes"][0]
                slug = first["slug"] if singles else first["slug"] + "--vr-" + key[:8]
                if not literal(slug) or (not singles and slug in by_slug):
                    raise ValueError("Slug provisional inválido o ya existente")
                root_index = None
            # No colapsar campos de negocio distintos al reunir productos.
            for column, role in info["field_roles"].items():
                if role == "parent":
                    values = {source[by_slug[slug_]["indexes"][0]][column] for slug_ in members}
                    if len(values - {""}) > 1:
                        raise ValueError("Campos de parent incompatibles entre productos relacionados")
            destinations[key] = {"slug": slug, "root_index": root_index, "template_index": template,
                                 "owners": owners}
            if root_index is not None:
                used_roots.add(slug)
        except ValueError as exc:
            invalid[key] = str(exc)
    # Si un grupo depende de una familia contradictoria, tampoco se reorganiza parcialmente.
    changed = True
    while changed:
        changed = False
        for key, dest in destinations.items():
            if key in invalid or dest["root_index"] is None:
                continue
            group = row_group[dest["root_index"]]
            if any(ref_families[(normalize(group["brand"]), ref)]
                   and not (ref_families[(normalize(group["brand"]), ref)] - invalid.keys())
                   for ref in group["references"]):
                invalid[key] = "La reorganización depende de evidencia contradictoria"
                changed = True
    valid = {key: dest for key, dest in destinations.items() if key not in invalid}
    originals = [dict(row) for row in source]
    additions = defaultdict(list)
    additions_origins = defaultdict(list)
    actions_by_group, evidence_by_group = defaultdict(set), defaultdict(set)
    verified, departures, conversions = set(), defaultdict(set), {}
    for key, dest in valid.items():
        family = families[key]
        slug = dest["slug"]
        template = source[dest["template_index"]]
        anchor_group = row_group[dest["template_index"]]
        anchor = max(anchor_group["indexes"])
        if family["kind"] == "single":
            index = min(dest["owners"])
            verified.add(index)
            evidence_by_group[anchor_group["slug"]].update(family["reports"])
            actions_by_group[anchor_group["slug"]].add("single")
            if anchor_group["kind"] != "single":
                new = dict(source[index])
                new.update(Slug=slug, Title=family["model"], Brands=anchor_group["brand"], Action="New Product")
                for column in OPTIONS:
                    new[column] = ""
                additions[anchor].append(new)
                additions_origins[anchor].append({"source_index": None, "copied_from_index": index, "role": "new_single"})
                originals[index]["Action"] = "Delete"
                departures[anchor_group["slug"]].add(index)
            continue
        if dest["root_index"] is None:
            root = dict(template)
            root.update(Slug=slug)
            # Recuperar la grafía de la marca de la plantilla, no inferir otra marca del archivo.
            root["Brands"] = row_group[dest["template_index"]]["brand"]
            for column in [*IDS, *OPTIONS, *[c for c, role in info["field_roles"].items() if role == "retail"]]:
                root[column] = ""
            if anchor_group["kind"] == "single":
                # La fila single pasa a parent. Solo los demás singles absorbidos
                # conservan su fila de origen con Delete.
                root["Action"] = "Re-Create"
                originals[dest["template_index"]] = root
                conversions[dest["template_index"]] = sorted(set(family["reports"]))
            else:
                root.update(Title=family["model"], Action="New Product")
                additions[anchor].append(root)
                additions_origins[anchor].append({"source_index": None, "template_index": dest["template_index"], "role": "new_parent"})
        else:
            verified.add(dest["root_index"])
        refs = sorted(family["variants"], key=lambda ref: (
            dest["template_index"] in conversions and ref != template["Part Numbers"],
            min(ownership[(family["brand"], ref)] or [len(source)])))
        for ref in refs:
            owners = ownership[(family["brand"], ref)]
            index = owners[0] if owners else None
            old = source[index] if index is not None else None
            child = dict(old) if old is not None else dict.fromkeys(frame.columns, "")
            child.update(Slug=slug, **{"Part Numbers": ref})
            options = family["variants"][ref]
            for column in OPTIONS:
                child[column] = ""
            for slot, (name, value) in enumerate(options):
                child[OPTIONS[2 * slot]], child[OPTIONS[2 * slot + 1]] = name, value
            same = (old is not None and row_group[index]["kind"] == "parent"
                    and old["Slug"] == slug and all(old[c] == child[c] for c in OPTIONS))
            if same:
                verified.add(index)
            else:
                child["Title"] = " / ".join(value for _, value in options)
                child["Brands"] = ""
                for column, role in info["field_roles"].items():
                    if role == "parent":
                        child[column] = ""
                child["Action"] = "New Product"
                additions[anchor].append(child)
                additions_origins[anchor].append({"source_index": None, "copied_from_index": index, "role": "new_child"})
                if index is not None and index not in conversions:
                    originals[index]["Action"] = "Delete"
                    departures[row_group[index]["slug"]].add(index)
                    actions_by_group[row_group[index]["slug"]].add("transfer_or_replace")
            for index_ in owners:
                evidence_by_group[row_group[index_]["slug"]].update(family["reports"])
            actions_by_group[anchor_group["slug"]].add("family")
        for index_ in dest["owners"]:
            verified.add(index_)
    for index in verified:
        if originals[index]["Action"] != "Delete" and index not in conversions:
            originals[index]["Action"] = "No Change"
    retained_roots = {dest["root_index"] for dest in valid.values() if dest["root_index"] is not None}
    for slug in departures:
        group = by_slug[slug]
        if group["kind"] == "parent":
            root_index = group["indexes"][0]
            remaining = [i for i in group["indexes"][1:] if originals[i]["Action"] != "Delete"]
            originals[root_index]["Action"] = "Re-Create" if remaining or root_index in retained_roots else "Delete"
    operations = []
    for group in groups:
        keys = {key for ref in group["references"] for key in ref_families[(normalize(group["brand"]), ref)]}
        active_keys = keys & valid.keys()
        all_covered = all(ref_families[(normalize(group["brand"]), ref)] & valid.keys() for ref in group["references"])
        status = "proposed" if active_keys or actions_by_group[group["slug"]] else "review"
        operation = {"slug": group["slug"], "status": status, "source_rows": group["source_rows"],
                     "fully_researched": all_covered, "evidence": sorted(evidence_by_group[group["slug"]])}
        if status == "review":
            operation["reason"] = "; ".join(group["issues"] or sorted({invalid[k] for k in keys if k in invalid})
                                            or ["Falta evidencia confirmada para las referencias existentes"])
        else:
            operation["kind"] = ("no_change" if actions_by_group[group["slug"]] == {"single"} and group["kind"] == "single"
                                 else "split" if len(active_keys) > 1 else "convert" if group["kind"] == "single" else "extend_or_correct")
            if not all_covered:
                operation["reason"] = "Traslado acreditado; quedan referencias existentes pendientes de investigación"
        operations.append(operation)
    output, lineage = [], []
    for index, row in enumerate(originals):
        output.append(row)
        lineage.append({"source_index": index, "role": "converted_parent" if index in conversions else "original",
                        "conversion_evidence": conversions.get(index, []), "before": source[index], "after": row})
        for new, origin in zip(additions[index], additions_origins[index], strict=True):
            output.append(new)
            lineage.append({**origin, "before": None, "after": new})
    validate_plan(source, output, lineage, info)
    return output, lineage, operations


def validate_plan(source, output, lineage, info):
    """No es posible exportar borrados sin sus filas originales y altas correspondientes."""
    from .families import IDS, OPTIONS
    original_map = defaultdict(list)
    active_refs = defaultdict(list)
    converted = {origin["source_index"]: origin for origin in lineage if origin.get("role") == "converted_parent"}
    for row, origin in zip(output, lineage, strict=True):
        if row["Action"] not in ACTION_VALUES:
            raise ValueError("Action inválida en la propuesta")
        index = origin.get("source_index")
        if index is not None:
            original_map[index].append(row)
            if index in converted:
                movable = [*IDS, *OPTIONS, *[c for c, role in info.get("field_roles", {}).items() if role == "retail"]]
                expected = {**source[index], **dict.fromkeys(movable, ""), "Action": "Re-Create"}
                if ({k: v for k, v in row.items() if k != "Status"} != {k: v for k, v in expected.items() if k != "Status"}
                        or not converted[index].get("conversion_evidence")):
                    raise ValueError("Conversión single a parent inválida o sin evidencia")
            elif any(row[column] != value for column, value in source[index].items() if column not in {"Action", "Status"}):
                raise ValueError("Una fila original fue modificada; solo puede cambiar Action")
        elif row["Action"] != "New Product":
            raise ValueError("Toda fila creada debe tener Action New Product")
    if set(original_map) != set(range(len(source))) or any(len(rows) != 1 for rows in original_map.values()):
        raise ValueError("Cada fila original debe conservarse exactamente una vez")
    new_rows = [r for r, o in zip(output, lineage, strict=True) if o.get("source_index") is None]
    for index, rows in original_map.items():
        if rows[0]["Action"] != "Delete" or not source[index]["Part Numbers"]:
            continue
        if not any(r["Part Numbers"] == source[index]["Part Numbers"] for r in new_rows):
            # Una orden Delete que ya venía en el archivo no la inventó el programa.
            if source[index].get("Action") != "Delete":
                raise ValueError("Se programó Delete sin una fila nueva de destino")
    # Los duplicados intencionales son únicamente Delete + New Product, nunca dos altas activas.
    for row in new_rows:
        if row["Part Numbers"]:
            active_refs[(row["Slug"], row["Part Numbers"])].append(row)
    if any(len(rows) > 1 for rows in active_refs.values()):
        raise ValueError("Referencia nueva duplicada en el destino")
    row_groups = {i: group for group in info["groups"] for i in group["indexes"]}
    roots = defaultdict(list)
    for row in output:
        if row["Action"] != "Delete" and row["Brands"] and not row["Part Numbers"] and not row["SKU"]:
            roots[row["Slug"]].append(row)
    for row in new_rows:
        if row["Part Numbers"] and not row["Brands"] and len(roots[row["Slug"]]) != 1:
            raise ValueError("Una variante nueva debe tener un único parent activo")
    for index, rows in original_map.items():
        row = rows[0]
        if row["Action"] not in {"Delete", "Re-Create"} or index not in row_groups:
            continue
        group = row_groups[index]
        if row["Action"] == "Re-Create":
            if index in converted:
                if group["kind"] != "single" or index != group["indexes"][0]:
                    raise ValueError("Solo se puede convertir la fila de un single")
                copied = [(r, origin) for r, origin in zip(output, lineage, strict=True)
                          if origin.get("copied_from_index") == index and r["Action"] == "New Product"]
                specific = [*IDS, *[c for c, role in info.get("field_roles", {}).items() if role == "retail"]]
                if (len(copied) != 1 or copied[0][0]["Slug"] != row["Slug"]
                        or copied[0][0]["Brands"] or any(copied[0][0][c] != source[index][c] for c in specific)):
                    raise ValueError("Los datos core del single deben conservarse en una única hija nueva")
                position = next(i for i, r in enumerate(output) if r is row)
                if (position + 1 >= len(output) or output[position + 1] is not copied[0][0]
                        or len([r for r in new_rows if r["Slug"] == row["Slug"] and r["Part Numbers"]]) < 2):
                    raise ValueError("La primera hija debe ser el single original y deben existir al menos dos variantes")
            elif group["kind"] != "parent" or index != group["indexes"][0]:
                raise ValueError("Re-Create solo se permite en un parent existente")
            if not any(r["Slug"] == row["Slug"] and r["Part Numbers"] and r["Action"] != "Delete" for r in output):
                raise ValueError("Un parent sin hijas de destino debe llevar Delete")
        elif group["kind"] == "parent" and index == group["indexes"][0]:
            if any(original_map[i][0]["Action"] != "Delete" for i in group["indexes"][1:]):
                raise ValueError("No se puede eliminar un parent que conserva hijas")
    brands = {r["Slug"]: normalize(r["Brands"]) for r in output if r["Brands"] and r["Action"] != "Delete"}
    active, skus = defaultdict(list), defaultdict(list)
    new_ids = {id(row) for row in new_rows}
    for row in output:
        if row["Action"] == "Delete":
            continue
        if row["Part Numbers"]:
            active[(brands.get(row["Slug"], ""), row["Part Numbers"])].append(row)
        if row["SKU"]:
            skus[row["SKU"]].append(row)
    for rows in [*active.values(), *skus.values()]:
        if len(rows) > 1 and any(id(row) in new_ids for row in rows):
            raise ValueError("Un alta duplica una referencia o SKU que sigue activo")
