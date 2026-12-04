import 'package:flutter/material.dart';

import '../models/dashboard_payload.dart';
import '../models/mobile_agent_app_state.dart';
import '../models/view_preferences.dart';
import '../theme/app_theme.dart';
import '../widgets/dashboard_components.dart';
import '../widgets/research_workspace_widgets.dart';

class CompanyWorkspaceScreen extends StatefulWidget {
  const CompanyWorkspaceScreen({
    super.key,
    required this.state,
    required this.preferences,
    required this.onUpdatePreferences,
    required this.onBackToSearch,
    required this.onOpenProduct,
  });

  final MobileAgentAppState state;
  final ViewPreferences preferences;
  final ValueChanged<ViewPreferences> onUpdatePreferences;
  final VoidCallback onBackToSearch;
  final ValueChanged<String> onOpenProduct;

  @override
  State<CompanyWorkspaceScreen> createState() => _CompanyWorkspaceScreenState();
}

class _CompanyWorkspaceScreenState extends State<CompanyWorkspaceScreen> {
  ResearchEvidenceItem? _selectedEvidence;

  @override
  Widget build(BuildContext context) {
    final payload = widget.state.activePayload;
    final snapshot = payload.companySnapshot;
    final spotlightProduct = _spotlightProduct(snapshot.products);
    final selectedEvidence =
        _selectedEvidence ??
        _defaultEvidence(snapshot, spotlightProduct, payload.sourceIndex);
    final sourceBreakdown = _sourceBreakdown(payload.sourceIndex);

    return LayoutBuilder(
      builder: (BuildContext context, BoxConstraints constraints) {
        final isWide = constraints.maxWidth >= 1260;
        return ListView(
          padding: const EdgeInsets.fromLTRB(8, 4, 8, 28),
          children: <Widget>[
            _CompanyBreadcrumb(
              onBackToSearch: widget.onBackToSearch,
              profileLabel: snapshot.internalProfile.profileLabel,
            ),
            const SizedBox(height: 18),
            PageIntro(
              eyebrow:
                  '${snapshot.officialClassification.label} · COMPANY RESEARCH PAGE',
              title: snapshot.name,
              subtitle:
                  '${snapshot.description}\n\nTicker: ${snapshot.ticker} · Last updated: ${widget.state.generatedAt.split('T').first} · Data sources: filings, presentations, product pages, transcripts, and retained web evidence.',
              trailing: _CompanyHeaderBoard(
                snapshot: snapshot,
                comparisonCount: payload.comparisonHub.comparisonCount,
                peerCount: payload.peerUniverse.eligibleCompanyCount,
                reviewCount:
                    payload.reviewQueue.candidateForReviewCount +
                    payload.reviewQueue.needsReviewCount,
              ),
            ),
            const SizedBox(height: 18),
            if (isWide)
              Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: <Widget>[
                  SizedBox(
                    width: 300,
                    child: _CompanyControlsColumn(
                      state: widget.state,
                      sourceBreakdown: sourceBreakdown,
                      preferences: widget.preferences,
                      onUpdatePreferences: widget.onUpdatePreferences,
                    ),
                  ),
                  const SizedBox(width: 18),
                  Expanded(
                    child: _CompanyMainColumn(
                      payload: payload,
                      preferences: widget.preferences,
                      spotlightProduct: spotlightProduct,
                      onOpenProduct: widget.onOpenProduct,
                      onSelectEvidence: _selectEvidence,
                    ),
                  ),
                  const SizedBox(width: 18),
                  SizedBox(
                    width: 340,
                    child: ResearchEvidenceViewer(
                      selectedEvidence: selectedEvidence,
                      emptyTitle: 'Evidence panel',
                      emptyHint:
                          'Tap a filing, product page, or product evidence chip to inspect what supports the current company-level view.',
                    ),
                  ),
                ],
              )
            else
              Column(
                children: <Widget>[
                  _CompanyControlsColumn(
                    state: widget.state,
                    sourceBreakdown: sourceBreakdown,
                    preferences: widget.preferences,
                    onUpdatePreferences: widget.onUpdatePreferences,
                  ),
                  const SizedBox(height: 18),
                  _CompanyMainColumn(
                    payload: payload,
                    preferences: widget.preferences,
                    spotlightProduct: spotlightProduct,
                    onOpenProduct: widget.onOpenProduct,
                    onSelectEvidence: _selectEvidence,
                  ),
                  const SizedBox(height: 18),
                  ResearchEvidenceViewer(
                    selectedEvidence: selectedEvidence,
                    emptyTitle: 'Evidence panel',
                    emptyHint:
                        'Tap a filing, product page, or product evidence chip to inspect what supports the current company-level view.',
                  ),
                ],
              ),
          ],
        );
      },
    );
  }

  ProductRecord _spotlightProduct(List<ProductRecord> products) {
    final ranked = <ProductRecord>[...products]
      ..sort(
        (ProductRecord a, ProductRecord b) =>
            b.topMatchCount.compareTo(a.topMatchCount),
      );
    return ranked.first;
  }

  ResearchEvidenceItem? _defaultEvidence(
    CompanySnapshot snapshot,
    ProductRecord spotlightProduct,
    List<SourceRecord> sourceIndex,
  ) {
    if (spotlightProduct.sources.isNotEmpty) {
      return ResearchEvidenceItem.fromSource(
        spotlightProduct.sources.first,
        excerpt: spotlightProduct.description,
        supportNote:
            '${spotlightProduct.productName} is the current spotlight product because it carries retained peer matches and sits inside ${spotlightProduct.segmentName}.',
      );
    }
    if (snapshot.sources.isNotEmpty) {
      return ResearchEvidenceItem.fromSource(
        snapshot.sources.first,
        excerpt: snapshot.description,
        supportNote:
            'This company-level source supports the overview and business context shown in the research page.',
      );
    }
    if (sourceIndex.isNotEmpty) {
      return ResearchEvidenceItem.fromSource(sourceIndex.first);
    }
    return null;
  }

  Map<String, int> _sourceBreakdown(List<SourceRecord> sources) {
    final breakdown = <String, int>{};
    for (final source in sources) {
      breakdown.update(
        source.type,
        (int current) => current + 1,
        ifAbsent: () => 1,
      );
    }
    return breakdown;
  }

  void _selectEvidence(ResearchEvidenceItem item) {
    setState(() {
      _selectedEvidence = item;
    });
  }
}

class _CompanyBreadcrumb extends StatelessWidget {
  const _CompanyBreadcrumb({
    required this.onBackToSearch,
    required this.profileLabel,
  });

  final VoidCallback onBackToSearch;
  final String profileLabel;

  @override
  Widget build(BuildContext context) {
    return Wrap(
      spacing: 12,
      runSpacing: 10,
      alignment: WrapAlignment.spaceBetween,
      crossAxisAlignment: WrapCrossAlignment.center,
      children: <Widget>[
        TextButton.icon(
          onPressed: onBackToSearch,
          icon: const Icon(Icons.arrow_back),
          label: const Text('Back to search'),
        ),
        Text(
          profileLabel,
          style: Theme.of(
            context,
          ).textTheme.labelLarge?.copyWith(color: AppTheme.slate),
        ),
      ],
    );
  }
}

class _CompanyControlsColumn extends StatelessWidget {
  const _CompanyControlsColumn({
    required this.state,
    required this.sourceBreakdown,
    required this.preferences,
    required this.onUpdatePreferences,
  });

  final MobileAgentAppState state;
  final Map<String, int> sourceBreakdown;
  final ViewPreferences preferences;
  final ValueChanged<ViewPreferences> onUpdatePreferences;

  @override
  Widget build(BuildContext context) {
    final snapshot = state.activePayload.companySnapshot;
    return Column(
      children: <Widget>[
        ResearchControlPanel(
          title: 'Research controls',
          subtitle:
              'Control confidence, review candidates, and what kinds of evidence are currently backing the research flow.',
          preferences: preferences,
          onPreferencesChanged: onUpdatePreferences,
          sourceBreakdown: sourceBreakdown,
          extraNotes: <String>[
            'The app distinguishes direct revenue disclosure from segment-level proxies and product mentions.',
            'This keeps the UI honest when exact product-level revenue is not separately disclosed.',
          ],
        ),
        const SizedBox(height: 16),
        DashboardSectionCard(
          title: 'Company facts',
          subtitle:
              'Structured identity and classification metadata from the current pipeline payload.',
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: <Widget>[
              DataPoint(label: 'Ticker', value: snapshot.ticker),
              const SizedBox(height: 10),
              DataPoint(
                label: 'Sector',
                value: snapshot.officialClassification.label,
              ),
              const SizedBox(height: 10),
              DataPoint(
                label: 'Routing',
                value: snapshot.routingDecision.profileLabel,
              ),
              const SizedBox(height: 10),
              DataPoint(
                label: 'Support level',
                value: snapshot.routingDecision.supportLevel,
              ),
              const SizedBox(height: 10),
              DataPoint(
                label: 'Data sources',
                value: '${snapshot.sources.length} company-level records',
              ),
            ],
          ),
        ),
      ],
    );
  }
}

class _CompanyMainColumn extends StatelessWidget {
  const _CompanyMainColumn({
    required this.payload,
    required this.preferences,
    required this.spotlightProduct,
    required this.onOpenProduct,
    required this.onSelectEvidence,
  });

  final DashboardPayload payload;
  final ViewPreferences preferences;
  final ProductRecord spotlightProduct;
  final ValueChanged<String> onOpenProduct;
  final ValueChanged<ResearchEvidenceItem> onSelectEvidence;

  @override
  Widget build(BuildContext context) {
    return Column(
      children: <Widget>[
        _ResearchSummaryCard(
          payload: payload,
          spotlightProduct: spotlightProduct,
          onSelectEvidence: onSelectEvidence,
        ),
        const SizedBox(height: 18),
        _SegmentOverviewCard(
          payload: payload,
          onSelectEvidence: onSelectEvidence,
        ),
        const SizedBox(height: 18),
        DashboardSectionCard(
          title: 'Product map',
          subtitle:
              'Each product node inherits company context, segment context, retained peer matches, and evidence sources. Tap a product to open the product-level comparison page.',
          child: Column(
            children: payload.companySnapshot.segments.map((
              SegmentRecord segment,
            ) {
              final products =
                  payload.companySnapshot.products
                      .where(
                        (ProductRecord product) =>
                            product.segmentId == segment.segmentId,
                      )
                      .where(preferences.includeProduct)
                      .toList()
                    ..sort(
                      (ProductRecord a, ProductRecord b) =>
                          b.topMatchCount.compareTo(a.topMatchCount),
                    );
              if (products.isEmpty) {
                return const SizedBox.shrink();
              }
              return Padding(
                padding: const EdgeInsets.only(bottom: 18),
                child: _SegmentProductMap(
                  segment: segment,
                  products: products,
                  payload: payload,
                  onOpenProduct: onOpenProduct,
                  onSelectEvidence: onSelectEvidence,
                ),
              );
            }).toList(),
          ),
        ),
      ],
    );
  }
}

class _ResearchSummaryCard extends StatelessWidget {
  const _ResearchSummaryCard({
    required this.payload,
    required this.spotlightProduct,
    required this.onSelectEvidence,
  });

  final DashboardPayload payload;
  final ProductRecord spotlightProduct;
  final ValueChanged<ResearchEvidenceItem> onSelectEvidence;

  @override
  Widget build(BuildContext context) {
    final snapshot = payload.companySnapshot;
    final summary =
        '${snapshot.ticker} appears concentrated in ${spotlightProduct.segmentName}. '
        '${spotlightProduct.productName} is currently the strongest product-level entry point in the retained dataset, with ${spotlightProduct.topMatchCount} comparable product matches across ${payload.peerUniverse.eligibleCompanyCount} public peers. '
        'Based on official filings, product pages, and retained peer evidence, this product family looks relevant to infrastructure spending, technology differentiation, and competitive positioning.';

    final relevance = _revenueRelevance(
      snapshot.segments.firstWhere(
        (SegmentRecord segment) =>
            segment.segmentId == spotlightProduct.segmentId,
      ),
    );
    final evidenceSources = <SourceRecord>[
      ...spotlightProduct.sources.take(2),
      ...snapshot.sources.take(1),
    ];

    return DashboardSectionCard(
      title: 'AI-generated research summary',
      subtitle:
          'The summary is not free-form chat output. It is tied to structured company, segment, product, and comparable records in the current payload.',
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: <Widget>[
          Text(summary, style: Theme.of(context).textTheme.bodyLarge),
          const SizedBox(height: 18),
          Wrap(
            spacing: 12,
            runSpacing: 12,
            children: <Widget>[
              _InsightChip(
                label: 'Product family',
                value: spotlightProduct.productFamily,
              ),
              _InsightChip(label: 'Company', value: snapshot.ticker),
              _InsightChip(
                label: 'Segment',
                value: spotlightProduct.segmentName,
              ),
              _InsightChip(label: 'Revenue relevance', value: relevance),
              _InsightChip(
                label: 'Competitive area',
                value: spotlightProduct.technologyTags.isNotEmpty
                    ? spotlightProduct.technologyTags.first
                    : 'Product-level peer mapping',
              ),
              _InsightChip(
                label: 'Confidence',
                value: spotlightProduct.sources.length >= 2 ? 'High' : 'Medium',
              ),
            ],
          ),
          const SizedBox(height: 18),
          LayoutBuilder(
            builder: (BuildContext context, BoxConstraints constraints) {
              final wide = constraints.maxWidth > 820;
              final panelWidth = wide
                  ? (constraints.maxWidth - 16) / 2
                  : constraints.maxWidth;
              return Wrap(
                spacing: 16,
                runSpacing: 16,
                children: <Widget>[
                  SizedBox(
                    width: panelWidth,
                    child: _TextInsightCard(
                      title: 'Why it matters for investors',
                      items: <String>[
                        'This product sits inside ${spotlightProduct.segmentName}, which anchors the current company profile.',
                        'Investors can use the retained product matches to test whether growth is driven by product differentiation, customer demand, or broader infrastructure cycles.',
                        'The evidence set makes it possible to compare ${snapshot.ticker} against peers without overstating product-level revenue precision.',
                      ],
                    ),
                  ),
                  SizedBox(
                    width: panelWidth,
                    child: _TextInsightCard(
                      title: 'Evidence used',
                      items: evidenceSources
                          .map((SourceRecord source) => source.title)
                          .toList(),
                    ),
                  ),
                ],
              );
            },
          ),
          const SizedBox(height: 16),
          Wrap(
            spacing: 10,
            runSpacing: 10,
            children: evidenceSources.map((SourceRecord source) {
              return EvidenceChip(
                label: source.title,
                color: AppTheme.seafoam,
                onTap: () {
                  onSelectEvidence(
                    ResearchEvidenceItem.fromSource(
                      source,
                      excerpt: spotlightProduct.description,
                      supportNote:
                          '${source.title} supports the current company summary because it is linked to ${spotlightProduct.productName} or to the broader company context.',
                    ),
                  );
                },
              );
            }).toList(),
          ),
        ],
      ),
    );
  }

  String _revenueRelevance(SegmentRecord segment) {
    final percent = segment.revenuePercent;
    if (percent != null) {
      if (percent >= 50) {
        return 'High';
      }
      if (percent >= 20) {
        return 'Medium';
      }
      return 'Low';
    }
    return 'Segment-level proxy';
  }
}

class _SegmentOverviewCard extends StatelessWidget {
  const _SegmentOverviewCard({
    required this.payload,
    required this.onSelectEvidence,
  });

  final DashboardPayload payload;
  final ValueChanged<ResearchEvidenceItem> onSelectEvidence;

  @override
  Widget build(BuildContext context) {
    return DashboardSectionCard(
      title: 'Business segment overview',
      subtitle:
          'This is the bridge from company-level understanding into product-level research. It frames what matters before you compare specific products.',
      child: Wrap(
        spacing: 16,
        runSpacing: 16,
        children: payload.companySnapshot.segments.map((SegmentRecord segment) {
          final products = payload.companySnapshot.products
              .where(
                (ProductRecord product) =>
                    product.segmentId == segment.segmentId,
              )
              .take(3)
              .toList();
          return SizedBox(
            width: 320,
            child: Container(
              padding: const EdgeInsets.all(18),
              decoration: BoxDecoration(
                color: AppTheme.paper.withValues(alpha: 0.92),
                borderRadius: BorderRadius.circular(22),
                border: Border.all(color: AppTheme.border),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: <Widget>[
                  Text(
                    segment.segmentName,
                    style: Theme.of(context).textTheme.titleLarge,
                  ),
                  const SizedBox(height: 8),
                  Text(
                    'Estimated revenue importance: ${_segmentImportance(segment)}',
                    style: Theme.of(context).textTheme.bodyMedium,
                  ),
                  const SizedBox(height: 8),
                  Text(
                    'Key products: ${products.map((ProductRecord p) => p.productName).join(', ')}',
                    style: Theme.of(context).textTheme.bodyMedium,
                  ),
                  const SizedBox(height: 8),
                  Text(
                    'Investor relevance: ${_investorRelevance(segment)}',
                    style: Theme.of(
                      context,
                    ).textTheme.bodyMedium?.copyWith(color: AppTheme.ink),
                  ),
                  if (products.isNotEmpty) ...<Widget>[
                    const SizedBox(height: 12),
                    Wrap(
                      spacing: 8,
                      runSpacing: 8,
                      children: products
                          .expand(
                            (ProductRecord product) => product.sources.take(1),
                          )
                          .take(2)
                          .map((SourceRecord source) {
                            return EvidenceChip(
                              label: source.title,
                              onTap: () {
                                onSelectEvidence(
                                  ResearchEvidenceItem.fromSource(source),
                                );
                              },
                            );
                          })
                          .toList(),
                    ),
                  ],
                ],
              ),
            ),
          );
        }).toList(),
      ),
    );
  }

  String _segmentImportance(SegmentRecord segment) {
    final revenuePercent = segment.revenuePercent;
    if (revenuePercent != null) {
      if (revenuePercent >= 50) {
        return 'Very high';
      }
      if (revenuePercent >= 20) {
        return 'Medium';
      }
      return 'Low';
    }
    if (segment.productCount >= 3) {
      return 'Core coverage proxy';
    }
    return 'Needs proxy';
  }

  String _investorRelevance(SegmentRecord segment) {
    final normalized = segment.segmentName.toLowerCase();
    if (normalized.contains('network')) {
      return 'Core business driver';
    }
    if (normalized.contains('software') || normalized.contains('automation')) {
      return 'Margin expansion and recurring software potential';
    }
    if (normalized.contains('service')) {
      return 'Supportive, but less product-differentiated';
    }
    return 'Requires more manual review';
  }
}

class _SegmentProductMap extends StatelessWidget {
  const _SegmentProductMap({
    required this.segment,
    required this.products,
    required this.payload,
    required this.onOpenProduct,
    required this.onSelectEvidence,
  });

  final SegmentRecord segment;
  final List<ProductRecord> products;
  final DashboardPayload payload;
  final ValueChanged<String> onOpenProduct;
  final ValueChanged<ResearchEvidenceItem> onSelectEvidence;

  @override
  Widget build(BuildContext context) {
    return DashboardSectionCard(
      title: segment.segmentName,
      subtitle: segment.description,
      trailing: Wrap(
        spacing: 10,
        runSpacing: 10,
        children: <Widget>[
          if (segment.revenuePercent != null)
            PillTag(
              label: '${segment.revenuePercent!.round()}% segment revenue',
              color: AppTheme.lagoon,
            ),
          PillTag(label: '${products.length} products', color: AppTheme.border),
        ],
      ),
      child: LayoutBuilder(
        builder: (BuildContext context, BoxConstraints constraints) {
          final isWide = constraints.maxWidth > 940;
          final cardWidth = isWide
              ? (constraints.maxWidth - 16) / 2
              : constraints.maxWidth;
          return Wrap(
            spacing: 16,
            runSpacing: 16,
            children: products.map((ProductRecord product) {
              return SizedBox(
                width: cardWidth.clamp(280.0, 520.0),
                child: _ProductMapCard(
                  payload: payload,
                  segment: segment,
                  product: product,
                  onOpenProduct: onOpenProduct,
                  onSelectEvidence: onSelectEvidence,
                ),
              );
            }).toList(),
          );
        },
      ),
    );
  }
}

class _ProductMapCard extends StatelessWidget {
  const _ProductMapCard({
    required this.payload,
    required this.segment,
    required this.product,
    required this.onOpenProduct,
    required this.onSelectEvidence,
  });

  final DashboardPayload payload;
  final SegmentRecord segment;
  final ProductRecord product;
  final ValueChanged<String> onOpenProduct;
  final ValueChanged<ResearchEvidenceItem> onSelectEvidence;

  @override
  Widget build(BuildContext context) {
    final bestMatch = product.topMatches.isNotEmpty
        ? product.topMatches.first
        : null;
    final relevance = segment.revenuePercent != null
        ? segment.revenuePercent! >= 50
              ? 'High revenue relevance'
              : 'Segment revenue proxy'
        : 'Segment-level proxy';

    return InkWell(
      onTap: () => onOpenProduct(product.productId),
      borderRadius: BorderRadius.circular(24),
      child: Container(
        padding: const EdgeInsets.all(20),
        decoration: BoxDecoration(
          color: AppTheme.parchment.withValues(alpha: 0.96),
          borderRadius: BorderRadius.circular(24),
          border: Border.all(color: AppTheme.border),
          boxShadow: <BoxShadow>[
            BoxShadow(
              color: AppTheme.seafoam.withValues(alpha: 0.05),
              blurRadius: 18,
              offset: const Offset(0, 10),
            ),
          ],
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: <Widget>[
            Wrap(
              spacing: 10,
              runSpacing: 10,
              alignment: WrapAlignment.spaceBetween,
              crossAxisAlignment: WrapCrossAlignment.center,
              children: <Widget>[
                ConstrainedBox(
                  constraints: const BoxConstraints(maxWidth: 280),
                  child: Text(
                    product.productName,
                    style: Theme.of(context).textTheme.titleLarge,
                  ),
                ),
                PillTag(
                  label: product.sources.length >= 2
                      ? 'HIGH CONFIDENCE'
                      : 'NEEDS REVIEW',
                  color: product.sources.length >= 2
                      ? AppTheme.lagoon
                      : AppTheme.amber,
                ),
              ],
            ),
            const SizedBox(height: 10),
            Text(
              product.description,
              maxLines: 3,
              overflow: TextOverflow.ellipsis,
              style: Theme.of(context).textTheme.bodyMedium,
            ),
            const SizedBox(height: 12),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: <Widget>[
                PillTag(label: relevance, color: AppTheme.seafoam),
                PillTag(label: _productType(product), color: AppTheme.border),
                if (product.topMatchCount > 0)
                  PillTag(
                    label: '${product.topMatchCount} comparables',
                    color: AppTheme.lagoon,
                  ),
              ],
            ),
            if (bestMatch != null) ...<Widget>[
              const SizedBox(height: 14),
              Text(
                'Top pipeline signal: ${payload.peerCompanyName(bestMatch.peerCompanyId)} · ${(bestMatch.confidenceScore * 100).round()}%',
                style: Theme.of(
                  context,
                ).textTheme.bodyMedium?.copyWith(color: AppTheme.ink),
              ),
            ],
            const SizedBox(height: 14),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: product.sources.take(2).map((SourceRecord source) {
                return EvidenceChip(
                  label: source.title,
                  onTap: () {
                    onSelectEvidence(
                      ResearchEvidenceItem.fromSource(
                        source,
                        excerpt: product.description,
                        supportNote:
                            '${source.title} is linked to ${product.productName}, which is why the product is displayed in the current product map.',
                      ),
                    );
                  },
                );
              }).toList(),
            ),
            const SizedBox(height: 16),
            Row(
              children: <Widget>[
                Expanded(
                  child: Text(
                    product.importanceNote.isNotEmpty
                        ? product.importanceNote
                        : 'Open the product detail page to inspect comparable matches and investment relevance.',
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                    style: Theme.of(context).textTheme.bodyMedium,
                  ),
                ),
                const SizedBox(width: 12),
                const Icon(Icons.arrow_forward, color: AppTheme.ink),
              ],
            ),
          ],
        ),
      ),
    );
  }

  String _productType(ProductRecord product) {
    final normalized =
        '${product.segmentName} ${product.productFamily} '
                '${product.technologyTags.join(' ')}'
            .toLowerCase();
    if (normalized.contains('software') || normalized.contains('automation')) {
      return 'Software';
    }
    if (normalized.contains('service')) {
      return 'Service';
    }
    return 'Hardware';
  }
}

class _CompanyHeaderBoard extends StatelessWidget {
  const _CompanyHeaderBoard({
    required this.snapshot,
    required this.comparisonCount,
    required this.peerCount,
    required this.reviewCount,
  });

  final CompanySnapshot snapshot;
  final int comparisonCount;
  final int peerCount;
  final int reviewCount;

  @override
  Widget build(BuildContext context) {
    return ConstrainedBox(
      constraints: const BoxConstraints(maxWidth: 480),
      child: Wrap(
        spacing: 12,
        runSpacing: 12,
        children: <Widget>[
          _HeaderMetricCard(label: 'Ticker', value: snapshot.ticker),
          _HeaderMetricCard(
            label: 'Peers',
            value: '$peerCount',
            accent: AppTheme.lagoon,
          ),
          _HeaderMetricCard(
            label: 'Comparisons',
            value: '$comparisonCount',
            accent: AppTheme.seafoam,
          ),
          _HeaderMetricCard(
            label: 'Review',
            value: '$reviewCount',
            accent: AppTheme.amber,
          ),
        ],
      ),
    );
  }
}

class _HeaderMetricCard extends StatelessWidget {
  const _HeaderMetricCard({
    required this.label,
    required this.value,
    this.accent = AppTheme.border,
  });

  final String label;
  final String value;
  final Color accent;

  @override
  Widget build(BuildContext context) {
    return Container(
      width: 150,
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: accent.withValues(alpha: 0.10),
        borderRadius: BorderRadius.circular(18),
        border: Border.all(color: accent.withValues(alpha: 0.24)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: <Widget>[
          Text(
            label.toUpperCase(),
            style: Theme.of(context).textTheme.labelMedium,
          ),
          const SizedBox(height: 8),
          Text(value, style: Theme.of(context).textTheme.titleLarge),
        ],
      ),
    );
  }
}

class _InsightChip extends StatelessWidget {
  const _InsightChip({required this.label, required this.value});

  final String label;
  final String value;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 12),
      decoration: BoxDecoration(
        color: AppTheme.paper.withValues(alpha: 0.9),
        borderRadius: BorderRadius.circular(18),
        border: Border.all(color: AppTheme.border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: <Widget>[
          Text(
            label.toUpperCase(),
            style: Theme.of(context).textTheme.labelMedium,
          ),
          const SizedBox(height: 6),
          Text(
            value,
            style: Theme.of(
              context,
            ).textTheme.titleMedium?.copyWith(color: AppTheme.ink),
          ),
        ],
      ),
    );
  }
}

class _TextInsightCard extends StatelessWidget {
  const _TextInsightCard({required this.title, required this.items});

  final String title;
  final List<String> items;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(18),
      decoration: BoxDecoration(
        color: AppTheme.paper.withValues(alpha: 0.92),
        borderRadius: BorderRadius.circular(22),
        border: Border.all(color: AppTheme.border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: <Widget>[
          Text(title, style: Theme.of(context).textTheme.titleMedium),
          const SizedBox(height: 12),
          BulletList(items: items),
        ],
      ),
    );
  }
}
