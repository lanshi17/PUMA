package org.puma.questions;

import org.springframework.data.domain.Pageable;
import org.springframework.data.domain.Sort;

/**
 * Arbitrary offset pagination for the public API, which exposes {@code limit}/{@code offset} rather
 * than page numbers. Ordering always comes from the repository method name.
 */
final class OffsetPageable implements Pageable {
    private final long offset;
    private final int size;

    OffsetPageable(long offset, int size) {
        if (offset < 0 || size < 1) {
            throw new IllegalArgumentException("offset must be >= 0 and size >= 1");
        }
        this.offset = offset;
        this.size = size;
    }

    @Override
    public int getPageNumber() {
        return (int) (offset / size);
    }

    @Override
    public int getPageSize() {
        return size;
    }

    @Override
    public long getOffset() {
        return offset;
    }

    @Override
    public Sort getSort() {
        return Sort.unsorted();
    }

    @Override
    public Pageable next() {
        return new OffsetPageable(offset + size, size);
    }

    @Override
    public Pageable previousOrFirst() {
        return hasPrevious() ? new OffsetPageable(offset - size, size) : first();
    }

    @Override
    public Pageable first() {
        return new OffsetPageable(0, size);
    }

    @Override
    public Pageable withPage(int pageNumber) {
        return new OffsetPageable((long) pageNumber * size, size);
    }

    @Override
    public boolean hasPrevious() {
        return offset > 0;
    }

    @Override
    public boolean equals(Object other) {
        return other instanceof OffsetPageable pageable && pageable.offset == offset && pageable.size == size;
    }

    @Override
    public int hashCode() {
        return Long.hashCode(offset) * 31 + size;
    }

    @Override
    public String toString() {
        return "OffsetPageable[offset=" + offset + ", size=" + size + "]";
    }
}
