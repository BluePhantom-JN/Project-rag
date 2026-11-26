import { Component, OnInit, inject, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { DocumentService } from '../../../core/services/document.service';
import { KnowledgeBaseService } from '../../../core/services/knowledge-base.service';
import { Document, DocumentProcessingStatus } from '../../../core/models/document.model';
import { KnowledgeBase } from '../../../core/models/knowledge-base.model';
import { FileSizePipe } from '../../../shared/pipes/file-size.pipe';

@Component({
  selector: 'app-document-list',
  standalone: true,
  imports: [CommonModule, FormsModule, FileSizePipe],
  template: `
    <div class="docs-page">
      <div class="page-header">
        <div>
          <h2>Document Ingestion & Indexing</h2>
          <p class="subtitle">Upload files to Kafka async ingestion pipeline, extract text chunks, and index vectors in Qdrant</p>
        </div>
        <div class="header-actions">
          <button class="secondary-btn" (click)="loadDocuments()">
            <span class="material-icons-round">refresh</span> Refresh
          </button>
          <button class="primary-btn" (click)="openUploadModal()">
            <span class="material-icons-round">upload_file</span> Upload Document
          </button>
        </div>
      </div>

      <!-- Filter Bar -->
      <div class="filter-bar">
        <div class="filter-group">
          <label>Filter by Knowledge Base:</label>
          <select [(ngModel)]="selectedKbId" (change)="onKbFilterChange()" class="filter-select">
            <option value="">All Knowledge Bases</option>
            @for (kb of knowledgeBases(); track kb.kb_id) {
              <option [value]="kb.kb_id">{{ kb.name }}</option>
            }
          </select>
        </div>
        <span class="count-badge">{{ documents().length }} documents</span>
      </div>

      <!-- Documents Table -->
      <div class="table-card">
        <table class="docs-table">
          <thead>
            <tr>
              <th>Document Name</th>
              <th>Format</th>
              <th>Size</th>
              <th>Status</th>
              <th>Chunks</th>
              <th>Ingested</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            @for (doc of documents(); track doc.doc_id) {
              <tr>
                <td>
                  <div class="doc-name-cell">
                    <span class="material-icons-round doc-type-icon">{{ getFileIcon(doc.content_type) }}</span>
                    <span class="font-semibold">{{ doc.filename }}</span>
                  </div>
                </td>
                <td><span class="font-mono text-xs uppercase">{{ getFormatLabel(doc.filename) }}</span></td>
                <td>{{ doc.file_size | fileSize }}</td>
                <td>
                  <span class="badge" [ngClass]="getStatusBadgeClass(doc.status)">
                    @if (isProcessing(doc.status)) {
                      <span class="status-spinner"></span>
                    }
                    {{ doc.status }}
                  </span>
                </td>
                <td>
                  <span class="chunk-pill font-mono">{{ doc.chunk_count || 0 }}</span>
                </td>
                <td class="text-xs text-muted">{{ doc.created_at | date:'short' }}</td>
                <td>
                  <button class="delete-btn" (click)="onDelete(doc)" title="Delete Document">
                    <span class="material-icons-round">delete</span>
                  </button>
                </td>
              </tr>
            } @empty {
              <tr>
                <td colspan="7" class="empty-cell">
                  <span class="material-icons-round">folder_open</span>
                  <p>No documents uploaded yet. Upload a document to start indexing.</p>
                </td>
              </tr>
            }
          </tbody>
        </table>
      </div>

      <!-- Upload Modal -->
      @if (showUploadModal()) {
        <div class="modal-backdrop" (click)="closeUploadModal()">
          <div class="modal-card" (click)="$event.stopPropagation()">
            <div class="modal-header">
              <h3>Upload Enterprise Document</h3>
              <button class="close-btn" (click)="closeUploadModal()">
                <span class="material-icons-round">close</span>
              </button>
            </div>

            <div class="modal-body">
              <div class="form-group">
                <label for="targetKb">Target Knowledge Base</label>
                <select id="targetKb" [(ngModel)]="uploadTargetKbId" class="form-control">
                  @for (kb of knowledgeBases(); track kb.kb_id) {
                    <option [value]="kb.kb_id">{{ kb.name }}</option>
                  }
                </select>
              </div>

              <!-- Drag & Drop Zone -->
              <div
                class="drop-zone"
                [class.drag-over]="isDragging()"
                (dragover)="onDragOver($event)"
                (dragleave)="onDragLeave($event)"
                (drop)="onFileDrop($event)"
                (click)="fileInput.click()"
              >
                <input
                  #fileInput
                  type="file"
                  hidden
                  accept=".pdf,.docx,.txt,.csv,.md"
                  (change)="onFileSelected($event)"
                />
                <span class="material-icons-round drop-icon">cloud_upload</span>
                <p class="drop-text">
                  @if (selectedFile()) {
                    <span class="selected-filename">{{ selectedFile()?.name }}</span>
                    <span class="selected-size">({{ selectedFile()?.size | fileSize }})</span>
                  } @else {
                    Drag & drop file here or <span class="browse-link">browse</span>
                  }
                </p>
                <span class="supported-formats">Supported: PDF, DOCX, TXT, CSV, Markdown (up to 50MB)</span>
              </div>

              @if (uploadError()) {
                <div class="error-banner">
                  <span class="material-icons-round">error</span>
                  <span>{{ uploadError() }}</span>
                </div>
              }
            </div>

            <div class="modal-footer">
              <button type="button" class="btn-cancel" (click)="closeUploadModal()">Cancel</button>
              <button
                type="button"
                [disabled]="!selectedFile() || !uploadTargetKbId || isUploading()"
                (click)="onUpload()"
                class="primary-btn"
              >
                @if (isUploading()) {
                  <span class="status-spinner"></span> Ingesting...
                } @else {
                  Start Ingestion
                }
              </button>
            </div>
          </div>
        </div>
      }
    </div>
  `,
  styles: [`
    .docs-page {
      padding: 32px;
      display: flex;
      flex-direction: column;
      gap: 24px;
      overflow-y: auto;
    }

    .page-header {
      display: flex;
      justify-content: space-between;
      align-items: center;

      h2 {
        margin: 0 0 6px;
        font-size: 1.5rem;
        font-weight: 700;
        color: var(--text-primary);
      }

      .subtitle {
        margin: 0;
        font-size: 0.875rem;
        color: var(--text-secondary);
      }

      .header-actions {
        display: flex;
        gap: 12px;
      }
    }

    .primary-btn {
      display: flex;
      align-items: center;
      gap: 8px;
      background: var(--accent-primary);
      color: white;
      border: none;
      border-radius: 8px;
      padding: 10px 18px;
      font-size: 0.9rem;
      font-weight: 600;
      cursor: pointer;

      &:hover:not(:disabled) { background: var(--accent-primary-hover); }
      &:disabled { opacity: 0.6; cursor: not-allowed; }
    }

    .secondary-btn {
      display: flex;
      align-items: center;
      gap: 6px;
      background: var(--bg-surface-elevated);
      border: 1px solid var(--border-color);
      color: var(--text-primary);
      border-radius: 8px;
      padding: 10px 16px;
      font-size: 0.9rem;
      cursor: pointer;

      &:hover { background: var(--bg-surface-hover); }
    }

    .filter-bar {
      display: flex;
      justify-content: space-between;
      align-items: center;

      .filter-group {
        display: flex;
        align-items: center;
        gap: 10px;

        label {
          font-size: 0.85rem;
          color: var(--text-secondary);
        }

        .filter-select {
          background: var(--bg-surface);
          border: 1px solid var(--border-color);
          border-radius: 8px;
          padding: 8px 12px;
          color: var(--text-primary);
          font-size: 0.875rem;
          outline: none;
        }
      }

      .count-badge {
        font-size: 0.8rem;
        color: var(--text-muted);
      }
    }

    .table-card {
      background: var(--bg-surface);
      border: 1px solid var(--border-color);
      border-radius: 12px;
      overflow: hidden;
    }

    .docs-table {
      width: 100%;
      border-collapse: collapse;
      text-align: left;
      font-size: 0.875rem;

      th {
        padding: 14px 18px;
        background: var(--bg-surface-elevated);
        color: var(--text-secondary);
        font-weight: 600;
        border-bottom: 1px solid var(--border-color);
      }

      td {
        padding: 16px 18px;
        border-bottom: 1px solid var(--border-color);
        color: var(--text-primary);
      }

      tr:last-child td { border-bottom: none; }

      .doc-name-cell {
        display: flex;
        align-items: center;
        gap: 10px;

        .doc-type-icon {
          color: var(--accent-primary);
          font-size: 20px;
        }
      }

      .chunk-pill {
        background: var(--bg-surface-elevated);
        padding: 2px 8px;
        border-radius: 4px;
        font-size: 0.8rem;
      }

      .delete-btn {
        background: transparent;
        border: none;
        color: var(--text-muted);
        cursor: pointer;
        padding: 4px;

        &:hover { color: var(--accent-error); }
      }

      .empty-cell {
        text-align: center;
        padding: 60px;
        color: var(--text-muted);

        span { font-size: 40px; }
        p { margin: 8px 0 0; }
      }
    }

    .status-spinner {
      display: inline-block;
      width: 10px;
      height: 10px;
      border: 2px solid currentColor;
      border-top-color: transparent;
      border-radius: 50%;
      animation: spin 0.8s linear infinite;
      margin-right: 4px;
    }

    /* Modal Backdrop */
    .modal-backdrop {
      position: fixed;
      top: 0;
      left: 0;
      width: 100vw;
      height: 100vh;
      background: rgba(0, 0, 0, 0.7);
      backdrop-filter: blur(4px);
      z-index: 1000;
      display: flex;
      align-items: center;
      justify-content: center;
      padding: 24px;
    }

    .modal-card {
      width: 100%;
      max-width: 520px;
      background: var(--bg-surface);
      border: 1px solid var(--border-color);
      border-radius: 12px;
      box-shadow: 0 16px 40px rgba(0, 0, 0, 0.5);
      overflow: hidden;
    }

    .modal-header {
      padding: 20px 24px;
      border-bottom: 1px solid var(--border-color);
      display: flex;
      justify-content: space-between;
      align-items: center;

      h3 { margin: 0; font-size: 1.2rem; font-weight: 600; color: var(--text-primary); }

      .close-btn {
        background: transparent;
        border: none;
        color: var(--text-secondary);
        cursor: pointer;
      }
    }

    .modal-body {
      padding: 24px;
      display: flex;
      flex-direction: column;
      gap: 20px;
    }

    .form-group {
      display: flex;
      flex-direction: column;
      gap: 6px;

      label { font-size: 0.85rem; font-weight: 500; color: var(--text-secondary); }

      .form-control {
        background: var(--bg-surface-elevated);
        border: 1px solid var(--border-color);
        border-radius: 8px;
        padding: 10px 12px;
        color: var(--text-primary);
        font-size: 0.9rem;
        outline: none;
      }
    }

    .drop-zone {
      border: 2px dashed var(--border-color);
      border-radius: 12px;
      padding: 36px 20px;
      text-align: center;
      cursor: pointer;
      transition: all 0.2s ease;
      display: flex;
      flex-direction: column;
      align-items: center;
      gap: 8px;
      background: var(--bg-surface-elevated);

      &:hover, &.drag-over {
        border-color: var(--accent-primary);
        background: rgba(59, 130, 246, 0.05);
      }

      .drop-icon { font-size: 40px; color: var(--accent-primary); }

      .drop-text {
        margin: 0;
        font-size: 0.9rem;
        color: var(--text-secondary);

        .browse-link { color: var(--accent-primary); font-weight: 500; }
        .selected-filename { color: var(--text-primary); font-weight: 600; }
        .selected-size { margin-left: 6px; color: var(--text-muted); font-size: 0.8rem; }
      }

      .supported-formats { font-size: 0.75rem; color: var(--text-muted); }
    }

    .modal-footer {
      padding: 16px 24px;
      border-top: 1px solid var(--border-color);
      display: flex;
      justify-content: flex-end;
      gap: 12px;

      .btn-cancel {
        background: transparent;
        border: 1px solid var(--border-color);
        color: var(--text-secondary);
        padding: 10px 18px;
        border-radius: 8px;
        cursor: pointer;
      }
    }

    .error-banner {
      display: flex;
      align-items: center;
      gap: 10px;
      padding: 12px;
      background: rgba(239, 68, 68, 0.15);
      border: 1px solid rgba(239, 68, 68, 0.3);
      border-radius: 8px;
      color: #f87171;
      font-size: 0.85rem;
    }

    @keyframes spin {
      to { transform: rotate(360deg); }
    }
  `]
})
export class DocumentListComponent implements OnInit {
  private docService = inject(DocumentService);
  private kbService = inject(KnowledgeBaseService);

  documents = signal<Document[]>([]);
  knowledgeBases = signal<KnowledgeBase[]>([]);
  selectedKbId = '';

  showUploadModal = signal<boolean>(false);
  uploadTargetKbId = '';
  selectedFile = signal<File | null>(null);
  isDragging = signal<boolean>(false);
  isUploading = signal<boolean>(false);
  uploadError = signal<string | null>(null);

  ngOnInit(): void {
    this.loadKnowledgeBases();
    this.loadDocuments();
  }

  loadKnowledgeBases(): void {
    this.kbService.listKnowledgeBases().subscribe({
      next: (kbs) => {
        this.knowledgeBases.set(kbs);
        if (kbs.length > 0 && !this.uploadTargetKbId) {
          this.uploadTargetKbId = kbs[0].kb_id;
        }
      },
      error: () => {}
    });
  }

  loadDocuments(): void {
    this.docService.listDocuments(this.selectedKbId || undefined).subscribe({
      next: (docs) => this.documents.set(docs),
      error: () => {}
    });
  }

  onKbFilterChange(): void {
    this.loadDocuments();
  }

  openUploadModal(): void {
    this.selectedFile.set(null);
    this.uploadError.set(null);
    if (this.knowledgeBases().length > 0 && !this.uploadTargetKbId) {
      this.uploadTargetKbId = this.knowledgeBases()[0].kb_id;
    }
    this.showUploadModal.set(true);
  }

  closeUploadModal(): void {
    this.showUploadModal.set(false);
  }

  onFileSelected(event: Event): void {
    const input = event.target as HTMLInputElement;
    if (input.files && input.files.length > 0) {
      this.selectedFile.set(input.files[0]);
    }
  }

  onDragOver(event: DragEvent): void {
    event.preventDefault();
    this.isDragging.set(true);
  }

  onDragLeave(event: DragEvent): void {
    event.preventDefault();
    this.isDragging.set(false);
  }

  onFileDrop(event: DragEvent): void {
    event.preventDefault();
    this.isDragging.set(false);
    if (event.dataTransfer?.files && event.dataTransfer.files.length > 0) {
      this.selectedFile.set(event.dataTransfer.files[0]);
    }
  }

  onUpload(): void {
    const file = this.selectedFile();
    const kbId = this.uploadTargetKbId;
    if (!file || !kbId) return;

    this.isUploading.set(true);
    this.uploadError.set(null);

    this.docService.uploadDocument(kbId, file).subscribe({
      next: () => {
        this.isUploading.set(false);
        this.closeUploadModal();
        this.loadDocuments();
      },
      error: (err) => {
        this.isUploading.set(false);
        this.uploadError.set(err.error?.error?.message || 'Upload failed.');
      }
    });
  }

  onDelete(doc: Document): void {
    if (!confirm(`Delete "${doc.filename}" and its associated vector chunks?`)) return;
    this.docService.deleteDocument(doc.doc_id).subscribe({
      next: () => this.loadDocuments(),
      error: () => {}
    });
  }

  isProcessing(status: DocumentProcessingStatus): boolean {
    return ['pending', 'parsing', 'chunking', 'embedding'].includes(status);
  }

  getStatusBadgeClass(status: DocumentProcessingStatus): string {
    switch (status) {
      case 'indexed': return 'badge-success';
      case 'failed': return 'badge-error';
      case 'pending': return 'badge-warning';
      default: return 'badge-info';
    }
  }

  getFileIcon(contentType: string): string {
    if (contentType.includes('pdf')) return 'picture_as_pdf';
    if (contentType.includes('word') || contentType.includes('docx')) return 'article';
    if (contentType.includes('csv')) return 'table_chart';
    return 'description';
  }

  getFormatLabel(filename: string): string {
    const parts = filename.split('.');
    return parts.length > 1 ? parts[parts.length - 1] : 'FILE';
  }
}
