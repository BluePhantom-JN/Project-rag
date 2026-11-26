import { Component, OnInit, inject, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { ActivatedRoute, RouterModule } from '@angular/router';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { KnowledgeBaseService } from '../../../core/services/knowledge-base.service';
import { KnowledgeBase } from '../../../core/models/knowledge-base.model';

@Component({
  selector: 'app-kb-detail',
  standalone: true,
  imports: [CommonModule, ReactiveFormsModule, RouterModule],
  template: `
    <div class="kb-detail-page">
      <div class="top-bar">
        <a routerLink="/knowledge-bases" class="back-link">
          <span class="material-icons-round">arrow_back</span> Back to Knowledge Bases
        </a>
      </div>

      @if (kb(); as currentKb) {
        <div class="detail-header">
          <div>
            <h2>{{ currentKb.name }}</h2>
            <p class="subtitle font-mono text-xs">Collection ID: {{ currentKb.kb_id }}</p>
          </div>
          <span class="badge badge-success">Active Qdrant Index</span>
        </div>

        @if (savedNotice()) {
          <div class="success-banner">
            <span class="material-icons-round">check_circle</span>
            <span>Configuration updated successfully.</span>
          </div>
        }

        <form [formGroup]="settingsForm" (ngSubmit)="onSave()" class="settings-grid">
          <!-- Chunking Parameters Card -->
          <div class="settings-card">
            <div class="card-title">
              <span class="material-icons-round">content_cut</span>
              <h3>Document Chunking Engine</h3>
            </div>
            <p class="card-desc">Defines boundary sizes and overlap windows applied when new documents are parsed.</p>

            <div class="form-group">
              <div class="label-row">
                <label for="chunk_size">Target Chunk Size</label>
                <span class="val-pill font-mono">{{ settingsForm.get('chunk_size')?.value }} tokens</span>
              </div>
              <input
                id="chunk_size"
                type="range"
                min="128"
                max="2048"
                step="64"
                formControlName="chunk_size"
                class="range-slider"
              />
            </div>

            <div class="form-group">
              <div class="label-row">
                <label for="chunk_overlap">Overlap Window</label>
                <span class="val-pill font-mono">{{ settingsForm.get('chunk_overlap')?.value }} tokens</span>
              </div>
              <input
                id="chunk_overlap"
                type="range"
                min="0"
                max="256"
                step="16"
                formControlName="chunk_overlap"
                class="range-slider"
              />
            </div>
          </div>

          <!-- Retrieval Strategy Card -->
          <div class="settings-card">
            <div class="card-title">
              <span class="material-icons-round">search</span>
              <h3>Retrieval & Ranking Strategy</h3>
            </div>
            <p class="card-desc">Configure search algorithm, candidate oversampling, and cross-encoder reranking.</p>

            <div class="form-group">
              <label for="retrieval_strategy">Strategy</label>
              <select id="retrieval_strategy" formControlName="retrieval_strategy" class="form-control">
                <option value="hybrid">Hybrid Search (Dense Cosine + BM25 Lexical + RRF)</option>
                <option value="dense">Dense Vector Only (Cosine ANN)</option>
                <option value="sparse">Sparse Vector Only (BM25 Lexical)</option>
              </select>
            </div>

            <div class="form-group">
              <div class="label-row">
                <label for="top_k">Top-K Candidate Chunks</label>
                <span class="val-pill font-mono">{{ settingsForm.get('top_k')?.value }} chunks</span>
              </div>
              <input
                id="top_k"
                type="range"
                min="1"
                max="30"
                step="1"
                formControlName="top_k"
                class="range-slider"
              />
            </div>

            <div class="form-group">
              <label for="reranker_type">Cross-Encoder Reranker</label>
              <select id="reranker_type" formControlName="reranker_type" class="form-control">
                <option value="gemini">Gemini LLM Scoring (Highest Quality)</option>
                <option value="none">No-Op (Preserve RRF Rank)</option>
                <option value="mock">Calibrated Overlap (Development)</option>
              </select>
            </div>
          </div>

          <div class="actions-row">
            <button type="submit" [disabled]="settingsForm.invalid || isSaving()" class="save-btn">
              <span class="material-icons-round">save</span>
              @if (isSaving()) {
                Saving Changes...
              } @else {
                Save Retrieval Configuration
              }
            </button>
          </div>
        </form>
      }
    </div>
  `,
  styles: [`
    .kb-detail-page {
      padding: 32px;
      display: flex;
      flex-direction: column;
      gap: 24px;
      overflow-y: auto;
    }

    .back-link {
      display: flex;
      align-items: center;
      gap: 6px;
      color: var(--text-secondary);
      text-decoration: none;
      font-size: 0.875rem;

      &:hover { color: var(--text-primary); }
    }

    .detail-header {
      display: flex;
      justify-content: space-between;
      align-items: flex-start;

      h2 {
        margin: 0 0 4px;
        font-size: 1.5rem;
        font-weight: 700;
        color: var(--text-primary);
      }
    }

    .success-banner {
      display: flex;
      align-items: center;
      gap: 10px;
      padding: 12px 16px;
      background: rgba(16, 185, 129, 0.15);
      border: 1px solid rgba(16, 185, 129, 0.3);
      border-radius: 8px;
      color: #34d399;
      font-size: 0.875rem;
    }

    .settings-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(400px, 1fr));
      gap: 24px;
    }

    .settings-card {
      background: var(--bg-surface);
      border: 1px solid var(--border-color);
      border-radius: 12px;
      padding: 24px;
      display: flex;
      flex-direction: column;
      gap: 20px;

      .card-title {
        display: flex;
        align-items: center;
        gap: 10px;

        span { color: var(--accent-primary); font-size: 24px; }
        h3 { margin: 0; font-size: 1.1rem; font-weight: 600; color: var(--text-primary); }
      }

      .card-desc {
        margin: 0;
        font-size: 0.85rem;
        color: var(--text-secondary);
        line-height: 1.5;
      }
    }

    .form-group {
      display: flex;
      flex-direction: column;
      gap: 8px;

      label {
        font-size: 0.85rem;
        font-weight: 500;
        color: var(--text-secondary);
      }

      .label-row {
        display: flex;
        justify-content: space-between;
        align-items: center;
      }

      .val-pill {
        background: var(--bg-surface-elevated);
        border: 1px solid var(--border-color);
        padding: 2px 8px;
        border-radius: 6px;
        font-size: 0.8rem;
        color: var(--accent-primary);
      }

      .form-control {
        background: var(--bg-surface-elevated);
        border: 1px solid var(--border-color);
        border-radius: 8px;
        padding: 10px 14px;
        color: var(--text-primary);
        font-size: 0.9rem;
        outline: none;

        &:focus { border-color: var(--accent-primary); }
      }

      .range-slider {
        width: 100%;
        accent-color: var(--accent-primary);
        cursor: pointer;
      }
    }

    .actions-row {
      grid-column: 1 / -1;
      display: flex;
      justify-content: flex-end;
    }

    .save-btn {
      display: flex;
      align-items: center;
      gap: 8px;
      background: var(--accent-primary);
      color: white;
      border: none;
      border-radius: 8px;
      padding: 12px 24px;
      font-size: 0.95rem;
      font-weight: 600;
      cursor: pointer;

      &:hover:not(:disabled) { background: var(--accent-primary-hover); }
      &:disabled { opacity: 0.6; cursor: not-allowed; }
    }
  `]
})
export class KbDetailComponent implements OnInit {
  private route = inject(ActivatedRoute);
  private kbService = inject(KnowledgeBaseService);
  private fb = inject(FormBuilder);

  kb = signal<KnowledgeBase | null>(null);
  isSaving = signal<boolean>(false);
  savedNotice = signal<boolean>(false);

  settingsForm = this.fb.group({
    chunk_size: [512, [Validators.required, Validators.min(64)]],
    chunk_overlap: [64, [Validators.required, Validators.min(0)]],
    retrieval_strategy: ['hybrid', Validators.required],
    top_k: [5, [Validators.required, Validators.min(1)]],
    reranker_type: ['gemini', Validators.required]
  });

  ngOnInit(): void {
    const kbId = this.route.snapshot.paramMap.get('id');
    if (kbId) {
      this.loadKB(kbId);
    }
  }

  private loadKB(kbId: string): void {
    this.kbService.getKnowledgeBase(kbId).subscribe({
      next: (data) => {
        this.kb.set(data);
        this.settingsForm.patchValue({
          chunk_size: data.chunking_config?.chunk_size || 512,
          chunk_overlap: data.chunking_config?.chunk_overlap || 64,
          retrieval_strategy: data.retrieval_config?.retrieval_strategy || 'hybrid',
          top_k: data.retrieval_config?.top_k || 5,
          reranker_type: data.retrieval_config?.reranker_type || 'gemini'
        });
      },
      error: () => {}
    });
  }

  onSave(): void {
    const current = this.kb();
    if (!current || this.settingsForm.invalid) return;

    this.isSaving.set(true);
    this.savedNotice.set(false);

    const val = this.settingsForm.value;
    this.kbService.updateKnowledgeBase(current.kb_id, {
      chunk_size: Number(val.chunk_size),
      chunk_overlap: Number(val.chunk_overlap),
      retrieval_strategy: val.retrieval_strategy as any,
      top_k: Number(val.top_k),
      reranker_type: val.reranker_type as any
    }).subscribe({
      next: (updated) => {
        this.kb.set(updated);
        this.isSaving.set(false);
        this.savedNotice.set(true);
        setTimeout(() => this.savedNotice.set(false), 4000);
      },
      error: () => {
        this.isSaving.set(false);
      }
    });
  }
}
