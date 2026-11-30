"""Building-level ASTER project model with reusable/repeated storeys."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .engine import PlanRequest, WallPath
from .site import SiteContext
from .slabs import SlabOption


@dataclass(frozen=True)
class FloorLevel:
    level_id: str
    name: str
    elevation_mm: float
    wall_paths: tuple[WallPath, ...]
    slab_options: tuple[SlabOption, ...]
    repeated_from_level_id: str | None = None

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "FloorLevel":
        if float(raw["elevation_mm"]) < 0:
            raise ValueError("Floor elevation cannot be negative")
        walls = tuple(
            WallPath(
                points_mm=tuple((float(point[0]), float(point[1])) for point in wall["points_mm"]),
                height_mm=float(wall["height_mm"]),
                base_elevation_mm=float(wall.get("base_elevation_mm", 0)),
                element_id=str(wall.get("element_id", f"{raw['level_id']}:wall-{wall_index}")),
            )
            for wall_index, wall in enumerate(raw.get("wall_paths", []))
        )
        repeated = raw.get("repeated_from_level_id")
        slab_options = tuple(SlabOption.from_dict(x) for x in raw.get("slab_options", []))
        if repeated and (walls or slab_options):
            raise ValueError("A repeated floor must reference source geometry instead of duplicating walls or slabs")
        return cls(
            level_id=str(raw["level_id"]),
            name=str(raw["name"]),
            elevation_mm=float(raw["elevation_mm"]),
            wall_paths=walls,
            slab_options=slab_options,
            repeated_from_level_id=str(repeated) if repeated else None,
        )


@dataclass(frozen=True)
class ExpandedSlabOption:
    floor_level_id: str
    floor_name: str
    slab_elevation_mm: float
    option: SlabOption


@dataclass(frozen=True)
class PlanImportReference:
    filename: str
    file_format: str
    import_status: str
    source_units: str | None
    source_reference: str | None


@dataclass(frozen=True)
class ProjectDefinition:
    project_id: str
    project_name: str
    design_service_life_years: int
    assessment_horizons_years: tuple[int, ...]
    site: SiteContext
    floors: tuple[FloorLevel, ...]
    imported_plans: tuple[PlanImportReference, ...]

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "ProjectDefinition":
        life = int(raw.get("design_service_life_years", 50))
        horizons = tuple(int(x) for x in raw.get("assessment_horizons_years", [life]))
        if life <= 0 or not horizons or any(x <= 0 for x in horizons):
            raise ValueError("Project design life and assessment horizons must be positive years")
        floors = tuple(FloorLevel.from_dict(x) for x in raw.get("building", {}).get("floors", []))
        ids = [floor.level_id for floor in floors]
        if len(ids) != len(set(ids)):
            raise ValueError("Floor level IDs must be unique")
        prior: set[str] = set()
        previous_elevation = -1.0
        for floor in floors:
            if floor.elevation_mm <= previous_elevation:
                raise ValueError("Floor elevations must be strictly increasing")
            if floor.repeated_from_level_id and floor.repeated_from_level_id not in prior:
                raise ValueError("Repeated floor must refer to an earlier existing floor")
            prior.add(floor.level_id)
            previous_elevation = floor.elevation_mm
        imports = tuple(
            PlanImportReference(
                filename=str(x["filename"]),
                file_format=str(x["file_format"]).upper(),
                import_status=str(x.get("import_status", "not_imported")),
                source_units=x.get("source_units"),
                source_reference=x.get("source_reference"),
            )
            for x in raw.get("imported_plans", [])
        )
        return cls(
            project_id=str(raw["project_id"]),
            project_name=str(raw["project_name"]),
            design_service_life_years=life,
            assessment_horizons_years=horizons,
            site=SiteContext.from_dict(raw),
            floors=floors,
            imported_plans=imports,
        )

    def _resolve_floor(self, floor: FloorLevel) -> tuple[WallPath, ...]:
        if floor.repeated_from_level_id is None:
            return floor.wall_paths
        source = next((x for x in self.floors if x.level_id == floor.repeated_from_level_id), None)
        if source is None:
            raise ValueError(f"Unknown repeated floor source: {floor.repeated_from_level_id}")
        return self._resolve_floor(source)

    def flattened_wall_paths(self) -> tuple[WallPath, ...]:
        """Expand floor repetition into absolute-elevation wall paths."""
        result: list[WallPath] = []
        for floor in self.floors:
            for wall in self._resolve_floor(floor):
                result.append(WallPath(
                    points_mm=wall.points_mm,
                    height_mm=wall.height_mm,
                    base_elevation_mm=floor.elevation_mm + wall.base_elevation_mm,
                    element_id=f"{floor.level_id}:{wall.element_id or 'wall'}",
                ))
        return tuple(result)


    def _resolve_floor_record(self, floor: FloorLevel) -> FloorLevel:
        if floor.repeated_from_level_id is None:
            return floor
        source = next((x for x in self.floors if x.level_id == floor.repeated_from_level_id), None)
        if source is None:
            raise ValueError(f"Unknown repeated floor source: {floor.repeated_from_level_id}")
        return self._resolve_floor_record(source)

    def flattened_slab_options(self) -> tuple[ExpandedSlabOption, ...]:
        """Expand source slab alternatives onto every repeated storey elevation."""
        expanded: list[ExpandedSlabOption] = []
        for floor in self.floors:
            source = self._resolve_floor_record(floor)
            for option in source.slab_options:
                expanded.append(ExpandedSlabOption(
                    floor_level_id=floor.level_id,
                    floor_name=floor.name,
                    slab_elevation_mm=floor.elevation_mm,
                    option=option,
                ))
        return tuple(expanded)

    def make_plan_request(
        self,
        *,
        layer_height_mm: float,
        bead_width_mm: float,
        requested_speed_mm_s: float,
    ) -> PlanRequest:
        if not self.floors:
            raise ValueError("Building has no floor levels or wall geometry")
        return PlanRequest(
            job_id=self.project_id,
            wall_paths=self.flattened_wall_paths(),
            layer_height_mm=layer_height_mm,
            bead_width_mm=bead_width_mm,
            requested_speed_mm_s=requested_speed_mm_s,
            floor_count=len(self.floors),
        )
