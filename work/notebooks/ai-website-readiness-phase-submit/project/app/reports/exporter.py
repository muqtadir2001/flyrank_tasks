"""Export audit reports as CSV and pure-Python valid PDF 1.4 documents."""

from __future__ import annotations

import csv
import io
from typing import Any, Dict, List


def export_run_to_csv(report: Dict[str, Any]) -> str:
    """Serialize page-level audit, extractability, and category scores into CSV."""
    output = io.StringIO()
    fieldnames = [
        "run_id",
        "url",
        "depth",
        "discovery_source",
        "crawl_status",
        "http_status_code",
        "is_indexable",
        "response_time_ms",
        "title",
        "meta_description_length",
        "json_ld_valid_count",
        "schema_types",
        "extracted_word_count",
        "main_to_boilerplate_ratio",
        "readability_flesch_ease",
        "external_citation_count",
        "is_available",
        "unavailable_reason",
        "overall_score",
        "confidence_index",
        "technical_accessibility_score",
        "structured_data_quality_score",
        "content_extractability_score",
        "information_citation_quality_score",
        "ai_crawler_policy_score",
    ]
    writer = csv.DictWriter(output, fieldnames=fieldnames)
    writer.writeheader()
    run_id = report["run"]["run_id"]
    for p in report["pages"]:
        writer.writerow(
            {
                "run_id": run_id,
                "url": p.get("url"),
                "depth": p.get("depth"),
                "discovery_source": p.get("discovery_source"),
                "crawl_status": p.get("status"),
                "http_status_code": p.get("http_status_code"),
                "is_indexable": p.get("is_indexable"),
                "response_time_ms": p.get("response_time_ms"),
                "title": p.get("title"),
                "meta_description_length": p.get("meta_description_length"),
                "json_ld_valid_count": p.get("json_ld_valid_count"),
                "schema_types": "|".join(p.get("schema_types") or []),
                "extracted_word_count": p.get("extracted_word_count"),
                "main_to_boilerplate_ratio": p.get("main_to_boilerplate_ratio"),
                "readability_flesch_ease": p.get("readability_flesch_ease"),
                "external_citation_count": p.get("external_citation_count"),
                "is_available": p.get("is_available"),
                "unavailable_reason": p.get("unavailable_reason"),
                "overall_score": p.get("overall_score"),
                "confidence_index": p.get("confidence_index"),
                "technical_accessibility_score": p.get("technical_accessibility_score"),
                "structured_data_quality_score": p.get("structured_data_quality_score"),
                "content_extractability_score": p.get("content_extractability_score"),
                "information_citation_quality_score": p.get("information_citation_quality_score"),
                "ai_crawler_policy_score": p.get("ai_crawler_policy_score"),
            }
        )
    return output.getvalue()


def _escape_pdf_text(text: str) -> str:
    ascii_safe = text.encode("latin-1", errors="replace").decode("latin-1")
    return ascii_safe.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _wrap_line(text: str, width: int = 88) -> List[str]:
    words = text.split()
    if not words:
        return [""]
    lines: List[str] = []
    current = words[0]
    for w in words[1:]:
        if len(current) + 1 + len(w) <= width:
            current += " " + w
        else:
            lines.append(current)
            current = w
    lines.append(current)
    return lines


def export_run_to_pdf(report: Dict[str, Any]) -> bytes:
    """Generate a valid multi-page PDF 1.4 audit summary using pure Python."""
    run = report["run"]
    pages = report["pages"]

    lines: List[str] = [
        "AI Website Readiness & Generative Search Visibility Report",
        "=" * 72,
        f"Run ID: {run.get('run_id')}",
        f"Target URL: {run.get('seed_url')}   Domain: {run.get('domain')}",
        f"Completed: {run.get('completed_at') or run.get('created_at')}",
        f"Discovered: {run.get('pages_discovered')} | Audited: {run.get('pages_audited')} | Failed: {run.get('pages_failed')} | Filtered: {run.get('pages_filtered')}",
        f"Overall Readiness Score: {run.get('overall_readiness_score') if run.get('overall_readiness_score') is not None else 'Unavailable'} / 100.0",
        "Note: Readiness reflects technical and content extractability, not guaranteed LLM citation.",
        "",
        "Page-Level Readiness Summary",
        "-" * 72,
    ]

    for idx, p in enumerate(pages[:40], start=1):
        score_str = f"{p['overall_score']}/100" if p.get("overall_score") is not None else f"Unavailable ({p.get('unavailable_reason')})"
        lines.extend(_wrap_line(f"{idx}. {p.get('url')} [{p.get('status')}] -> Score: {score_str}"))
        if p.get("is_available"):
            lines.append(
                f"   Tech={p.get('technical_accessibility_score')}/25 | Schema={p.get('structured_data_quality_score')}/20 | "
                f"Content={p.get('content_extractability_score')}/25 | Citation={p.get('information_citation_quality_score')}/15 | "
                f"AI Policy={p.get('ai_crawler_policy_score')}/15"
            )
            for rec in (p.get("recommendations") or [])[:3]:
                lines.extend(
                    _wrap_line(f"   - [{rec['severity'].upper()}] {rec['problem_description']} ({rec['evidence']})")
                )
        lines.append("")

    # Paginate into 48 lines per PDF page
    lines_per_page = 48
    page_chunks = [lines[i : i + lines_per_page] for i in range(0, len(lines), lines_per_page)] or [["Empty Report"]]

    objects: List[bytes] = []
    # Object 1: Catalog, Object 2: Pages, Object 3: Font
    page_obj_ids: List[int] = []
    next_id = 4

    page_streams: List[tuple[int, int, bytes]] = []
    for chunk in page_chunks:
        stream_cmds = ["BT", "/F1 9.5 Tf", "45 750 Td", "13.5 TL"]
        for line in chunk:
            stream_cmds.append(f"({_escape_pdf_text(line)}) Tj T*")
        stream_cmds.append("ET")
        stream_bytes = "\n".join(stream_cmds).encode("latin-1")
        page_id = next_id
        content_id = next_id + 1
        next_id += 2
        page_obj_ids.append(page_id)
        page_streams.append((page_id, content_id, stream_bytes))

    kids_str = " ".join(f"{pid} 0 R" for pid in page_obj_ids)
    objects.append(b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n")
    objects.append(f"2 0 obj\n<< /Type /Pages /Kids [{kids_str}] /Count {len(page_obj_ids)} >>\nendobj\n".encode("latin-1"))
    objects.append(b"3 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Courier >>\nendobj\n")

    for page_id, content_id, stream_bytes in page_streams:
        objects.append(
            f"{page_id} 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R >> >> /Contents {content_id} 0 R >>\nendobj\n".encode("latin-1")
        )
        objects.append(
            f"{content_id} 0 obj\n<< /Length {len(stream_bytes)} >>\nstream\n".encode("latin-1")
            + stream_bytes
            + b"\nendstream\nendobj\n"
        )

    buffer = io.BytesIO()
    buffer.write(b"%PDF-1.4\n")
    offsets: List[int] = [0]
    for obj in objects:
        offsets.append(buffer.tell())
        buffer.write(obj)

    xref_pos = buffer.tell()
    buffer.write(f"xref\n0 {len(offsets)}\n".encode("latin-1"))
    buffer.write(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        buffer.write(f"{off:010d} 00000 n \n".encode("latin-1"))
    buffer.write(
        f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("latin-1")
    )
    return buffer.getvalue()
