#!/usr/bin/env python3
"""
cleanup.py — Dọn dẹp file trung gian sau khi render xong
Chạy: python cleanup.py --job-id 123 --keep-final
"""

import os
import glob
import argparse
import logging
from pathlib import Path
from datetime import datetime, timedelta

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)
log = logging.getLogger("cleanup")

MEDIA_BASE = Path(os.getenv("MEDIA_DIR", "./media"))


def cleanup_job(job_id: str, keep_final: bool = True):
    """Xóa file trung gian của 1 job cụ thể."""
    deleted = 0
    freed_bytes = 0

    dirs_to_clean = [
        MEDIA_BASE / "audio",
        MEDIA_BASE / "images",
        MEDIA_BASE / "scenes",
    ]
    if not keep_final:
        dirs_to_clean.append(MEDIA_BASE / "output")

    for d in dirs_to_clean:
        pattern = str(d / f"*{job_id}*")
        for f in glob.glob(pattern):
            try:
                size = os.path.getsize(f)
                os.remove(f)
                freed_bytes += size
                deleted += 1
                log.info(f"Deleted: {f}")
            except Exception as e:
                log.warning(f"Cannot delete {f}: {e}")

    log.info(f"✅ Job {job_id}: deleted {deleted} files, freed {freed_bytes / 1024 / 1024:.1f} MB")
    return deleted, freed_bytes


def cleanup_old_jobs(days: int = 7):
    """Xóa file cũ hơn N ngày."""
    cutoff = datetime.now() - timedelta(days=days)
    deleted = 0
    freed_bytes = 0

    for folder in MEDIA_BASE.rglob("*"):
        if folder.is_file():
            mtime = datetime.fromtimestamp(folder.stat().st_mtime)
            if mtime < cutoff:
                try:
                    size = folder.stat().st_size
                    folder.unlink()
                    freed_bytes += size
                    deleted += 1
                except Exception as e:
                    log.warning(f"Cannot delete {folder}: {e}")

    log.info(f"✅ Cleaned {deleted} old files, freed {freed_bytes / 1024 / 1024:.1f} MB")
    return deleted, freed_bytes


def disk_usage_report():
    """Báo cáo dung lượng disk."""
    total = 0
    report = {}
    for folder in ["audio", "images", "scenes", "output"]:
        path = MEDIA_BASE / folder
        if path.exists():
            size = sum(f.stat().st_size for f in path.rglob("*") if f.is_file())
            count = sum(1 for f in path.rglob("*") if f.is_file())
            report[folder] = {"size_mb": round(size / 1024 / 1024, 2), "files": count}
            total += size

    print("\n📊 Disk Usage Report:")
    print("-" * 40)
    for folder, info in report.items():
        print(f"  {folder:10s}: {info['size_mb']:8.1f} MB  ({info['files']} files)")
    print("-" * 40)
    print(f"  {'TOTAL':10s}: {total / 1024 / 1024:8.1f} MB")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Cleanup media files")
    parser.add_argument("--job-id", help="Specific job ID to clean")
    parser.add_argument("--keep-final", action="store_true", default=True, help="Keep final output video")
    parser.add_argument("--old-days", type=int, default=0, help="Delete files older than N days")
    parser.add_argument("--report", action="store_true", help="Show disk usage report")
    args = parser.parse_args()

    if args.report:
        disk_usage_report()
    elif args.job_id:
        cleanup_job(args.job_id, keep_final=args.keep_final)
    elif args.old_days > 0:
        cleanup_old_jobs(days=args.old_days)
    else:
        disk_usage_report()
