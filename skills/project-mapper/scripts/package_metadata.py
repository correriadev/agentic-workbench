"""Read declared package metadata from project-owned files."""

import json
from pathlib import PurePosixPath
from urllib.parse import urlsplit
from xml.etree import ElementTree


NODE_SCOPES = {
    "dependencies": "runtime",
    "devDependencies": "development",
    "peerDependencies": "peer",
    "optionalDependencies": "optional",
}


def manifest_kind(path):
    name = PurePosixPath(path).name.lower()
    if name.endswith((".csproj", ".fsproj", ".vbproj")):
        return "msbuild"
    if name.startswith("packages.") and name.endswith(".lock.json"):
        return "nuget-lock"
    return {
        "package.json": "npm",
        "package-lock.json": "npm-lock",
        "npm-shrinkwrap.json": "npm-lock",
        "directory.packages.props": "msbuild",
        "packages.lock.json": "nuget-lock",
        "pom.xml": "maven",
    }.get(name)


def text(value):
    if not isinstance(value, str) or not value.strip():
        return None
    if "://" in value:
        try:
            url = urlsplit(value)
            if url.netloc:
                return f"{url.scheme}://{url.hostname or ''}" + ("/…" if url.path else "")
        except ValueError:
            return "<unparsed URL>"
    return value.strip()


def object_value(value):
    if not isinstance(value, dict):
        raise ValueError("Expected an object in package metadata")
    return value


def dependency(path, consumer, ecosystem, package, scope, **details):
    return {
        "source": path,
        "consumer": consumer,
        "ecosystem": ecosystem,
        "package": package,
        "scope": scope,
        "status": "declared",
        **details,
    }


def node_declarations(data):
    for key, scope in NODE_SCOPES.items():
        for name, requirement in object_value(data.get(key, {})).items():
            yield key, scope, name, text(requirement)


def npm_manifest(path, data):
    workspaces = data.get("workspaces", [])
    if isinstance(workspaces, dict):
        workspaces = workspaces.get("packages", [])
    if not isinstance(workspaces, list):
        raise ValueError("Expected a list of workspace patterns")
    unit = {
        "manifest": path, "ecosystem": "node", "name": text(data.get("name")),
        "version": text(data.get("version")),
        "workspace_patterns": [item for item in workspaces if isinstance(item, str)],
        "package_manager": text(data.get("packageManager")),
        "consumer_surface_fields": [key for key in ("exports", "main", "bin", "types", "files")
                                    if key in data],
    }
    rows = [
        dependency(path, path, "node", name, scope, requested=version, locator=key)
        for key, scope, name, version in node_declarations(data)
    ]
    return unit, rows


def npm_lock(path, data):
    if not isinstance(data.get("packages"), dict):
        raise ValueError("npm lock metadata has no packages table; inspect its format directly")
    packages = data["packages"]
    lock_root = PurePosixPath(path).parent
    rows = []
    for location, value in sorted(packages.items()):
        entry = object_value(value)
        package_path = PurePosixPath(location)
        if "node_modules" in package_path.parts:
            name = location.rsplit("node_modules/", 1)[-1]
            rows.append(dependency(
                path, None, "node", name, "lock-entry", locator=location,
                status="locked", resolved=text(entry.get("version")),
                workspace_target=text(entry.get("resolved")) if entry.get("link") else None,
                dev=entry.get("dev") is True, optional=entry.get("optional") is True,
            ))
            continue

        consumer = (lock_root / package_path / "package.json").as_posix()
        for key, scope, name, requested in node_declarations(entry):
            row = dependency(
                path, consumer, "node", name, scope, requested=requested,
                locator=f"packages[{location!r}].{key}",
            )
            for parent in (package_path, *package_path.parents):
                installed = (parent / "node_modules" / name).as_posix()
                if installed not in packages:
                    continue
                resolution = object_value(packages[installed])
                version = text(resolution.get("version"))
                target = text(resolution.get("resolved")) if resolution.get("link") else None
                if version or target:
                    row.update(status="resolved", resolved=version,
                               workspace_target=target, resolved_at=installed)
                break
            rows.append(row)
    return None, rows


def nuget_lock(path, data, project_paths):
    location = PurePosixPath(path)
    projects = [candidate for candidate in project_paths
                if PurePosixPath(candidate).parent == location.parent]
    project_name = location.name[len("packages."):-len(".lock.json")]
    if location.name.lower() != "packages.lock.json":
        projects = [candidate for candidate in projects
                    if PurePosixPath(candidate).stem.casefold() == project_name.casefold()]
    consumer = projects[0] if len(projects) == 1 else None
    rows = []
    for framework, entries in object_value(data["dependencies"]).items():
        for name, item in object_value(entries).items():
            info = object_value(item)
            resolved = text(info.get("resolved"))
            rows.append(dependency(
                path, consumer, "dotnet", name, text(info.get("type")) or "lock-entry",
                framework=framework, requested=text(info.get("requested")), resolved=resolved,
                status="resolved" if resolved else "locked",
                locator=f"dependencies[{framework!r}][{name!r}]",
            ))
    return None, rows


def msbuild_manifest(path, root):
    central = PurePosixPath(path).name.lower() == "directory.packages.props"
    unit = None if central else {
        "manifest": path, "ecosystem": "dotnet", "name": PurePosixPath(path).stem,
        "frameworks": sorted({value for node in root.iter()
                              if node.tag in {"TargetFramework", "TargetFrameworks"}
                              if (value := text(node.text))}),
    }
    scopes = {
        "PackageReference": "package-reference", "PackageVersion": "central-version",
        "ProjectReference": "project",
    }
    rows = []
    parents = {child: parent for parent in root.iter() for child in parent}
    for item in root.iter():
        if item.tag not in scopes:
            continue
        name = item.get("Include") or item.get("Update") or item.get("Remove")
        if not name:
            continue
        selectors = []
        ancestor = item
        while ancestor is not None:
            if ancestor.get("Condition"):
                selectors.append(ancestor.get("Condition"))
            ancestor = parents.get(ancestor)
        rows.append(dependency(
            path, None if central else path, "dotnet", name, scopes[item.tag],
            requested=text(item.get("VersionOverride") or item.get("Version")
                           or item.findtext("VersionOverride") or item.findtext("Version")),
            status="removed" if item.get("Remove") else "declared",
            operation=next(key for key in ("Include", "Update", "Remove") if item.get(key)),
            conditions=selectors[::-1], locator=f"{item.tag} {name}",
            include_assets=text(item.get("IncludeAssets") or item.findtext("IncludeAssets")),
            exclude_assets=text(item.get("ExcludeAssets") or item.findtext("ExcludeAssets")),
            private_assets=text(item.get("PrivateAssets") or item.findtext("PrivateAssets")),
        ))
    return unit, rows


def maven_manifest(path, root):
    unit = {
        "manifest": path, "ecosystem": "jvm", "name": text(root.findtext("artifactId")),
        "group": text(root.findtext("groupId") or root.findtext("parent/groupId")),
        "version": text(root.findtext("version") or root.findtext("parent/version")),
        "packaging": text(root.findtext("packaging")),
        "modules": [],
    }
    rows = []
    profiles = [(None, root)] + [(text(p.findtext("id")), p) for p in root.findall("profiles/profile")]
    for profile, project in profiles:
        unit["modules"].extend(
            {"path": module, "profile": profile}
            for entry in project.findall("modules/module") if (module := text(entry.text))
        )
        for section, managed in (("dependencies", False), ("dependencyManagement/dependencies", True)):
            for item in project.findall(f"{section}/dependency"):
                artifact = text(item.findtext("artifactId"))
                group = text(item.findtext("groupId"))
                if not artifact or not group:
                    continue
                name = f"{group}:{artifact}"
                rows.append(dependency(
                    path, path, "jvm", name, text(item.findtext("scope")) or "compile",
                    requested=text(item.findtext("version")), managed=managed, profile=profile,
                    artifact_type=text(item.findtext("type")), classifier=text(item.findtext("classifier")),
                    optional=text(item.findtext("optional")),
                    locator=f"{section}/dependency[{name}]",
                ))
    parent = root.find("parent")
    if parent is not None:
        group, name = text(parent.findtext("groupId")), text(parent.findtext("artifactId"))
        if group and name:
            rows.append(dependency(
                path, path, "jvm", f"{group}:{name}", "parent",
                requested=text(parent.findtext("version")), locator="project/parent",
                relative_path=parent.findtext("relativePath"),
            ))
    return unit, rows


def parse_manifest(kind, path, content, project_paths):
    if kind in {"msbuild", "maven"}:
        root = ElementTree.fromstring(content)
        for node in root.iter():
            node.tag = node.tag.rsplit("}", 1)[-1]
        parse = msbuild_manifest if kind == "msbuild" else maven_manifest
        return parse(path, root)

    data = object_value(json.loads(content))
    if kind == "npm":
        return npm_manifest(path, data)
    if kind == "npm-lock":
        return npm_lock(path, data)
    return nuget_lock(path, data, project_paths)
