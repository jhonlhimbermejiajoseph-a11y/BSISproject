"""Picks which batches to take from: the earliest expiry first (FEFO), using the Min-Heap."""
from src.dsa.min_heap import MinHeap
from src.utils import database as db


def allocate_fefo(sku, quantity):
    """Pick batches earliest-expiry first, using the Min-Heap (FEFO).

    Returns (allocations, shortfall). allocations is a list of (batch, units_taken).
    """
    heap = MinHeap()
    heap.load(db.get_batches(sku, in_stock_only=True), "expiry_date")
    heap.drop_while(lambda b: b["expiry_date"] < db.today())      # skip expired batches
    allocations, need = [], quantity
    while need > 0 and not heap.is_empty():
        batch = heap.pop()
        take = min(batch["quantity"], need)
        allocations.append((batch, take))
        need -= take
    return allocations, need