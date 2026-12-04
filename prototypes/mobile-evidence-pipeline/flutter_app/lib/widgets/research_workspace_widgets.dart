import 'package:flutter/material.dart';

import '../models/dashboard_payload.dart';
import '../models/view_preferences.dart';
import '../theme/app_theme.dart';
import 'dashboard_components.dart';

enum ResearchNavSection {
  search,
  companyExplorer,
  productComparison,
  researchWorkspace,
  watchlist,
  settings,
}

extension ResearchNavSectionLabel on ResearchNavSection {
  String get label {
    switch (this) {
      case ResearchNavSection.search:
        return 'Search';
      case ResearchNavSection.companyExplorer:
        return 'Company Explorer';
      case ResearchNavSection.productComparison:
        return 'Product Comparison';
      case ResearchNavSection.researchWorkspace:
        return 'Research Workspace';
      case ResearchNavSection.watchlist:
        return 'Watchlist';
      case ResearchNavSection.settings:
        return 'Settings';
    }
  }
}

class ResearchTopNavigation extends StatelessWidget {
  const ResearchTopNavigation({
    super.key,
    required this.activeSection,
    required this.onSelect,
  });

  final ResearchNavSection activeSection;
  final ValueChanged<ResearchNavSection> onSelect;

  @override
  Widget build(BuildContext context) {
    final sections = ResearchNavSection.values;
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 16),
      decoration: BoxDecoration(
        color: AppTheme.parchment.withValues(alpha: 0.94),
        borderRadius: BorderRadius.circular(28),
        border: Border.all(color: AppTheme.border),
        boxShadow: <BoxShadow>[
          BoxShadow(
            color: AppTheme.seafoam.withValues(alpha: 0.06),
            blurRadius: 20,
            offset: const Offset(0, 10),
          ),
        ],
      ),
      child: Wrap(
        spacing: 18,
        runSpacing: 12,
        crossAxisAlignment: WrapCrossAlignment.center,
        alignment: WrapAlignment.spaceBetween,
        children: <Widget>[
          const _BrandLockup(),
          SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            child: Wrap(
              spacing: 10,
              runSpacing: 10,
              children: sections.map((ResearchNavSection section) {
                final isActive = section == activeSection;
                final isPlaceholder = switch (section) {
                  ResearchNavSection.search ||
                  ResearchNavSection.companyExplorer ||
                  ResearchNavSection.productComparison => false,
                  _ => true,
                };
                return InkWell(
                  onTap: () => onSelect(section),
                  borderRadius: BorderRadius.circular(16),
                  child: Container(
                    padding: const EdgeInsets.symmetric(
                      horizontal: 14,
                      vertical: 10,
                    ),
                    decoration: BoxDecoration(
                      color: isActive
                          ? AppTheme.lagoon.withValues(alpha: 0.12)
                          : AppTheme.paper.withValues(alpha: 0.76),
                      borderRadius: BorderRadius.circular(16),
                      border: Border.all(
                        color: isActive
                            ? AppTheme.lagoon.withValues(alpha: 0.34)
                            : AppTheme.border,
                      ),
                    ),
                    child: Row(
                      mainAxisSize: MainAxisSize.min,
                      children: <Widget>[
                        Text(
                          section.label,
                          style: Theme.of(context).textTheme.labelLarge
                              ?.copyWith(
                                color: isActive ? AppTheme.ink : AppTheme.slate,
                              ),
                        ),
                        if (isPlaceholder) ...<Widget>[
                          const SizedBox(width: 8),
                          const PillTag(label: 'MVP', color: AppTheme.border),
                        ],
                      ],
                    ),
                  ),
                );
              }).toList(),
            ),
          ),
          const PillTag(
            label: 'EVIDENCE-FIRST RESEARCH',
            color: AppTheme.seafoam,
          ),
        ],
      ),
    );
  }
}

class ResearchControlPanel extends StatelessWidget {
  const ResearchControlPanel({
    super.key,
    required this.title,
    required this.subtitle,
    required this.preferences,
    required this.onPreferencesChanged,
    required this.sourceBreakdown,
    this.extraNotes = const <String>[],
  });

  final String title;
  final String subtitle;
  final ViewPreferences preferences;
  final ValueChanged<ViewPreferences> onPreferencesChanged;
  final Map<String, int> sourceBreakdown;
  final List<String> extraNotes;

  @override
  Widget build(BuildContext context) {
    return DashboardSectionCard(
      title: title,
      subtitle: subtitle,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: <Widget>[
          Text(
            'Confidence level',
            style: Theme.of(context).textTheme.titleMedium,
          ),
          const SizedBox(height: 10),
          Wrap(
            spacing: 10,
            runSpacing: 10,
            children: ConfidencePreset.values.map((ConfidencePreset preset) {
              return ChoiceChip(
                label: Text(switch (preset) {
                  ConfidencePreset.all => 'All signals',
                  ConfidencePreset.focused => '60%+ confidence',
                  ConfidencePreset.strict => '80%+ confidence',
                }),
                selected: preferences.confidencePreset == preset,
                onSelected: (_) {
                  onPreferencesChanged(
                    preferences.copyWith(confidencePreset: preset),
                  );
                },
              );
            }).toList(),
          ),
          const SizedBox(height: 18),
          Text(
            'Research controls',
            style: Theme.of(context).textTheme.titleMedium,
          ),
          const SizedBox(height: 10),
          Wrap(
            spacing: 10,
            runSpacing: 10,
            children: <Widget>[
              FilterChip(
                label: const Text('Include review candidates'),
                selected: preferences.includeReviewCandidates,
                onSelected: (bool selected) {
                  onPreferencesChanged(
                    preferences.copyWith(includeReviewCandidates: selected),
                  );
                },
              ),
              FilterChip(
                label: const Text('Show only matched products'),
                selected: preferences.showOnlyProductsWithMatches,
                onSelected: (bool selected) {
                  onPreferencesChanged(
                    preferences.copyWith(showOnlyProductsWithMatches: selected),
                  );
                },
              ),
            ],
          ),
          const SizedBox(height: 18),
          Text(
            'Retrieved evidence coverage',
            style: Theme.of(context).textTheme.titleMedium,
          ),
          const SizedBox(height: 10),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: sourceBreakdown.entries.map((entry) {
              return PillTag(
                label: '${_formatSourceType(entry.key)} (${entry.value})',
                color: AppTheme.border,
              );
            }).toList(),
          ),
          if (extraNotes.isNotEmpty) ...<Widget>[
            const SizedBox(height: 18),
            Text(
              'Why this matters',
              style: Theme.of(context).textTheme.titleMedium,
            ),
            const SizedBox(height: 10),
            BulletList(items: extraNotes),
          ],
        ],
      ),
    );
  }
}

class ResearchEvidenceItem {
  const ResearchEvidenceItem({
    required this.title,
    required this.type,
    required this.date,
    required this.excerpt,
    required this.url,
    required this.scope,
    required this.supportNote,
  });

  final String title;
  final String type;
  final String date;
  final String excerpt;
  final String url;
  final String scope;
  final String supportNote;

  factory ResearchEvidenceItem.fromSource(
    SourceRecord source, {
    String? excerpt,
    String? supportNote,
  }) {
    return ResearchEvidenceItem(
      title: source.title,
      type: source.type,
      date: source.date,
      excerpt: excerpt ?? source.notes,
      url: source.url,
      scope: source.scope,
      supportNote:
          supportNote ??
          'This source is part of the structured evidence set retained by the pipeline.',
    );
  }

  factory ResearchEvidenceItem.fromEvidence(
    EvidenceRecord evidence, {
    SourceRecord? source,
    String? supportNote,
  }) {
    return ResearchEvidenceItem(
      title: source?.title ?? evidence.sourceTitle,
      type: source?.type ?? evidence.sourceType,
      date: source?.date ?? '',
      excerpt: evidence.claim,
      url: source?.url ?? evidence.sourceUrl,
      scope: source?.scope ?? evidence.sourceScope,
      supportNote:
          supportNote ??
          'The AI summary is grounded in this retrieved claim from the source set.',
    );
  }
}

class ResearchEvidenceViewer extends StatelessWidget {
  const ResearchEvidenceViewer({
    super.key,
    required this.selectedEvidence,
    required this.emptyTitle,
    required this.emptyHint,
  });

  final ResearchEvidenceItem? selectedEvidence;
  final String emptyTitle;
  final String emptyHint;

  @override
  Widget build(BuildContext context) {
    if (selectedEvidence == null) {
      return DashboardSectionCard(
        title: emptyTitle,
        subtitle: emptyHint,
        child: const EmptyStateCard(
          message: 'Select an evidence chip',
          hint:
              'When you tap a filing, product page, transcript, or match record, the supporting source will appear here.',
        ),
      );
    }

    final evidence = selectedEvidence!;
    return DashboardSectionCard(
      title: 'Evidence viewer',
      subtitle:
          'Users should be able to inspect why the system surfaced a conclusion instead of trusting a black-box answer.',
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: <Widget>[
          Text(evidence.title, style: Theme.of(context).textTheme.titleLarge),
          const SizedBox(height: 10),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: <Widget>[
              PillTag(
                label: _formatSourceType(evidence.type),
                color: AppTheme.seafoam,
              ),
              if (evidence.date.isNotEmpty)
                PillTag(label: evidence.date, color: AppTheme.border),
              if (evidence.scope.isNotEmpty)
                PillTag(
                  label: evidence.scope.toUpperCase(),
                  color: AppTheme.border,
                ),
            ],
          ),
          const SizedBox(height: 18),
          _EvidencePanelBlock(
            title: 'Relevant excerpt',
            body: evidence.excerpt,
          ),
          const SizedBox(height: 14),
          _EvidencePanelBlock(
            title: 'Why this supports the conclusion',
            body: evidence.supportNote,
          ),
          const SizedBox(height: 14),
          _EvidencePanelBlock(title: 'Source reference', body: evidence.url),
        ],
      ),
    );
  }
}

class EvidenceChip extends StatelessWidget {
  const EvidenceChip({
    super.key,
    required this.label,
    required this.onTap,
    this.color = AppTheme.border,
  });

  final String label;
  final VoidCallback onTap;
  final Color color;

  @override
  Widget build(BuildContext context) {
    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(999),
      child: PillTag(label: label, color: color),
    );
  }
}

class _EvidencePanelBlock extends StatelessWidget {
  const _EvidencePanelBlock({required this.title, required this.body});

  final String title;
  final String body;

  @override
  Widget build(BuildContext context) {
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: AppTheme.paper.withValues(alpha: 0.92),
        borderRadius: BorderRadius.circular(18),
        border: Border.all(color: AppTheme.border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: <Widget>[
          Text(
            title.toUpperCase(),
            style: Theme.of(
              context,
            ).textTheme.labelLarge?.copyWith(color: AppTheme.slate),
          ),
          const SizedBox(height: 8),
          SelectableText(
            body,
            style: Theme.of(
              context,
            ).textTheme.bodyMedium?.copyWith(color: AppTheme.ink),
          ),
        ],
      ),
    );
  }
}

class _BrandLockup extends StatelessWidget {
  const _BrandLockup();

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: <Widget>[
        Row(
          mainAxisSize: MainAxisSize.min,
          children: <Widget>[
            Container(
              width: 14,
              height: 14,
              decoration: const BoxDecoration(
                color: AppTheme.lagoon,
                shape: BoxShape.circle,
              ),
            ),
            const SizedBox(width: 10),
            Text(
              'Product-Level Equity Research Assistant',
              style: Theme.of(context).textTheme.titleLarge,
            ),
          ],
        ),
        const SizedBox(height: 4),
        Text(
          'Search, structure, compare, and verify product-level investment signals.',
          style: Theme.of(context).textTheme.bodyMedium,
        ),
      ],
    );
  }
}

String _formatSourceType(String raw) {
  final normalized = raw.toLowerCase();
  if (normalized.contains('10k')) {
    return '10-K';
  }
  if (normalized.contains('10q')) {
    return '10-Q';
  }
  if (normalized.contains('earnings')) {
    return 'Earnings';
  }
  if (normalized.contains('presentation')) {
    return 'Investor presentation';
  }
  if (normalized.contains('product')) {
    return 'Product page';
  }
  if (normalized.contains('homepage')) {
    return 'Company page';
  }
  if (normalized.contains('transcript')) {
    return 'Transcript';
  }
  return raw.replaceAll('_', ' ');
}
