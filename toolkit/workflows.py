"""Reviewed, local-only analytical workflows. No dynamic code imports."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import yaml

from toolkit.contracts import Workflow
from toolkit.drought import prepare_annual

SYNTHETIC_PDSI_SHA256 = (
    "54c2337cee4b48703aa5fe228ff83122eb335eb241202e1ac894b27869f0e88d"
)

OUTPUTS = ["monthly.csv", "annual.csv", "coverage.csv"]


def load_workflow(path: str | Path) -> Workflow:
    """Parse a strict workflow mapping, rejecting duplicate YAML keys."""

    class Loader(yaml.SafeLoader):
        pass

    def mapping(loader, node):
        result = {}
        for key_node, value_node in node.value:
            key = loader.construct_object(key_node)
            if type(key) is not str or key in result:
                raise ValueError("Duplicate or non-text workflow key")
            result[key] = loader.construct_object(value_node)
        return result

    Loader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, mapping)
    workflow = Workflow.from_dict(
        yaml.load(Path(path).read_text(encoding="utf-8-sig"), Loader=Loader)
    )
    validate_workflow(workflow)
    return workflow


def validate_workflow(workflow: Workflow) -> None:
    workflow.validate()
    if (
        workflow.workflow_id != "drought_summary"
        or workflow.version != "1"
        or workflow.entry_point != "drought_summary_v1"
    ):
        raise ValueError("Unsupported built-in workflow/version")
    if workflow.outputs != OUTPUTS or len(workflow.inputs) != 1:
        raise ValueError("Drought workflow requires one input and declared CSV outputs")
    if set(workflow.parameters) != {"divisions"}:
        raise ValueError("Drought parameters must contain only divisions")
    divisions = workflow.parameters["divisions"]
    if (
        type(divisions) is not list
        or not divisions
        or any(type(v) is not int or v <= 0 for v in divisions)
        or len(divisions) != len(set(divisions))
        or divisions != sorted(divisions)
    ):
        raise ValueError("Divisions must be distinct ascending positive integers")


def drought_summary_v1(input_path: Path, output_dir: Path, workflow: Workflow):
    """Read a local CSV; thresholds and complete-year rules are versioned code."""
    frame = pd.read_csv(input_path)
    if list(frame.columns) != ["date", "division", "pdsi"]:
        raise ValueError("Expected exactly date,division,pdsi CSV columns")
    if frame.empty or frame[["date", "division"]].isna().any().any():
        raise ValueError("Input requires dates and division identifiers")
    frame["date"] = pd.to_datetime(frame["date"], format="%Y-%m-%d", errors="raise")
    if (frame.date.dt.day != 1).any():
        raise ValueError("Expected first-of-month dates")
    if not pd.api.types.is_integer_dtype(frame.division) or (frame.division <= 0).any():
        raise ValueError("Expected positive integer division identifiers")
    monthly, annual, coverage = prepare_annual(frame, workflow.parameters["divisions"])
    for name, data in zip(OUTPUTS, (monthly, annual, coverage), strict=True):
        data.to_csv(
            output_dir / name,
            index=False,
            encoding="utf-8",
            lineterminator="\n",
            float_format="%.12f",
            date_format="%Y-%m-%d",
        )


# Registry keys are reviewed code, never module paths supplied by a workflow file.
REGISTRY = {"drought_summary_v1": drought_summary_v1}
