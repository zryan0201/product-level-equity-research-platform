import 'package:flutter/material.dart';

import '../models/dashboard_payload.dart';
import '../models/view_preferences.dart';
import '../theme/app_theme.dart';
import '../widgets/dashboard_components.dart';
import '../widgets/research_workspace_widgets.dart';

class ProductComparablesScreen extends StatefulWidget {
  const ProductComparablesScreen({
    super.key,
    required this.payload,
    required this.product,
    required this.preferences,
    required this.onUpdatePreferences,
    required this.onBackToCompany,
  });

  final DashboardPayload payload;
  final ProductRecord product;
  final ViewPreferences preferences;
  final ValueChanged<ViewPreferences> onUpdatePreferences;
  final VoidCallback onBackToCompany;

  @override
  State<ProductComparablesScreen> createState() =>
      _ProductComparablesScreenState();
}

class _ProductComparablesScreenState extends State<ProductComparablesScreen> {
  ResearchEvidenceItem? _selectedEvidence;

  @override
  Widget build(BuildContext context) {
    final rawComparisons = _comparisonsForProduct(
      widget.payload,
      widget.product.productId,
    );
    final comparisons = rawComparisons
        .where(widget.preferences.includeComparison)
        .toList();
    final selectedEvidence =
        _selectedEvidence ?? _defaultEvidence(widget.product, comparisons);
    final sourceBreakdown = _sourceBreakdown(
      widget.payload.sourceIndex,
      widget.product,
      rawComparisons,
    );
    final segment = widget.payload.companySnapshot.segments.firstWhere(
      (SegmentRecord item) => item.segmentId == widget.product.segmentId,
      orElse: () => SegmentRecord(
        segmentId: widget.product.segmentId,
        segmentName: widget.product.segmentName,
        description: '',
        revenuePercent: null,
        productCount: 0,
        products: const <ProductRef>[],
      ),
    );

    return LayoutBuilder(
      builder: (BuildContext context, BoxConstraints constraints) {
        final isWide = constraints.maxWidth >= 1260;
        return ListView(
          padding: const EdgeInsets.fromLTRB(8, 4, 8, 28),
          children: <Widget>[
            Wrap(
              spacing: 12,
              runSpacing: 10,
              alignment: WrapAlignment.spaceBetween,
              crossAxisAlignment: WrapCrossAlignment.center,
              children: <Widget>[
                TextButton.icon(
                  onPressed: widget.onBackToCompany,
                  icon: const Icon(Icons.arrow_back),
                  label: Text('Back to ${widget.payload.companySnapshot.name}'),
                ),
                Text(
                  '${widget.payload.companySnapshot.ticker} · ${widget.product.segmentName}',
                  style: Theme.of(
                    context,
                  ).textTheme.labelLarge?.copyWith(color: AppTheme.slate),
                ),
              ],
            ),
            const SizedBox(height: 18),
            PageIntro(
              eyebrow: '${widget.product.segmentName} · PRODUCT DETAIL PAGE',
              title: widget.product.productName,
              subtitle:
                  'Company: ${widget.payload.companySnapshot.ticker}\nCategory: ${_productCategory(widget.product)}\nSegment: ${widget.product.segmentName}\nProduct type: ${_productType(widget.product)}\nInvestor relevance: ${_investorRelevance(widget.product, segment)}',
              trailing: _ProductHeadlineBoard(
                comparisons: comparisons,
                product: widget.product,
              ),
            ),
            const SizedBox(height: 18),
            if (isWide)
              Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: <Widget>[
                  SizedBox(
                    width: 300,
                    child: _ProductControlsColumn(
                      product: widget.product,
                      segment: segment,
                      sourceBreakdown: sourceBreakdown,
                      preferences: widget.preferences,
                      onUpdatePreferences: widget.onUpdatePreferences,
                    ),
                  ),
                  const SizedBox(width: 18),
                  Expanded(
                    child: _ProductMainColumn(
                      payload: widget.payload,
                      product: widget.product,
                      segment: segment,
                      comparisons: comparisons,
                      rawComparisons: rawComparisons,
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
                          'Tap a product source or comparable evidence chip to inspect the support for product-level conclusions.',
                    ),
                  ),
                ],
              )
            else
              Column(
                children: <Widget>[
                  _ProductControlsColumn(
                    product: widget.product,
                    segment: segment,
                    sourceBreakdown: sourceBreakdown,
                    preferences: widget.preferences,
                    onUpdatePreferences: widget.onUpdatePreferences,
                  ),
                  const SizedBox(height: 18),
                  _ProductMainColumn(
                    payload: widget.payload,
                    product: widget.product,
                    segment: segment,
                    comparisons: comparisons,
                    rawComparisons: rawComparisons,
                    onSelectEvidence: _selectEvidence,
                  ),
                  const SizedBox(height: 18),
                  ResearchEvidenceViewer(
                    selectedEvidence: selectedEvidence,
                    emptyTitle: 'Evidence panel',
                    emptyHint:
                        'Tap a product source or comparable evidence chip to inspect the support for product-level conclusions.',
                  ),
                ],
              ),
          ],
        );
      },
    );
  }

  List<ComparisonCard> _comparisonsForProduct(
    DashboardPayload payload,
    String productId,
  ) {
    final group = payload.comparisonHub.byAnchorProduct.firstWhere(
      (AnchorComparisonGroup item) => item.anchorProductId == productId,
      orElse: () => AnchorComparisonGroup(
        anchorProductId: productId,
        anchorProductName: widget.product.productName,
        segmentName: widget.product.segmentName,
        matchCount: 0,
        topMatches: const <ComparisonCard>[],
      ),
    );
    final matches = <ComparisonCard>[...group.topMatches]
      ..sort(
        (ComparisonCard a, ComparisonCard b) =>
            b.confidenceScore.compareTo(a.confidenceScore),
      );
    return matches;
  }

  ResearchEvidenceItem? _defaultEvidence(
    ProductRecord product,
    List<ComparisonCard> comparisons,
  ) {
    if (comparisons.isNotEmpty && comparisons.first.evidence.isNotEmpty) {
      return ResearchEvidenceItem.fromEvidence(
        comparisons.first.evidence.first,
        supportNote:
            'This evidence is attached directly to the top retained comparable match for ${product.productName}.',
      );
    }
    if (product.sources.isNotEmpty) {
      return ResearchEvidenceItem.fromSource(
        product.sources.first,
        excerpt: product.description,
        supportNote:
            'This product-level source supports the description and investor relevance framing for ${product.productName}.',
      );
    }
    return null;
  }

  Map<String, int> _sourceBreakdown(
    List<SourceRecord> sourceIndex,
    ProductRecord product,
    List<ComparisonCard> rawComparisons,
  ) {
    final breakdown = <String, int>{};
    for (final source in product.sources) {
      breakdown.update(
        source.type,
        (int current) => current + 1,
        ifAbsent: () => 1,
      );
    }
    for (final comparison in rawComparisons) {
      for (final evidence in comparison.evidence) {
        breakdown.update(
          evidence.sourceType,
          (int current) => current + 1,
          ifAbsent: () => 1,
        );
      }
    }
    if (breakdown.isEmpty) {
      for (final source in sourceIndex.take(5)) {
        breakdown.update(
          source.type,
          (int current) => current + 1,
          ifAbsent: () => 1,
        );
      }
    }
    return breakdown;
  }

  void _selectEvidence(ResearchEvidenceItem item) {
    setState(() {
      _selectedEvidence = item;
    });
  }

  String _productCategory(ProductRecord product) {
    if (product.technologyTags.isNotEmpty) {
      return product.technologyTags.first;
    }
    if (product.productFamily.isNotEmpty) {
      return product.productFamily;
    }
    return 'Product-level offering';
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

  String _investorRelevance(ProductRecord product, SegmentRecord segment) {
    if ((segment.revenuePercent ?? 0) >= 50) {
      return 'High';
    }
    if (product.topMatchCount >= 2) {
      return 'High';
    }
    if (product.topMatchCount == 1) {
      return 'Medium';
    }
    return 'Needs verification';
  }
}

class _ProductControlsColumn extends StatelessWidget {
  const _ProductControlsColumn({
    required this.product,
    required this.segment,
    required this.sourceBreakdown,
    required this.preferences,
    required this.onUpdatePreferences,
  });

  final ProductRecord product;
  final SegmentRecord segment;
  final Map<String, int> sourceBreakdown;
  final ViewPreferences preferences;
  final ValueChanged<ViewPreferences> onUpdatePreferences;

  @override
  Widget build(BuildContext context) {
    return Column(
      children: <Widget>[
        ResearchControlPanel(
          title: 'Comparison controls',
          subtitle:
              'Tune confidence thresholds before reading comparable-product outputs. This keeps the product-level page honest about weak matches.',
          preferences: preferences,
          onPreferencesChanged: onUpdatePreferences,
          sourceBreakdown: sourceBreakdown,
          extraNotes: <String>[
            'Direct product revenue is rarely disclosed; the app falls back to segment-level revenue linkage when necessary.',
            'Review candidates stay available as long as you choose to keep them in scope.',
          ],
        ),
        const SizedBox(height: 16),
        DashboardSectionCard(
          title: 'Revenue linkage',
          subtitle:
              'Many public companies do not disclose product-level revenue directly, so the app distinguishes hard disclosure from segment-level proxy.',
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: <Widget>[
              DataPoint(
                label: 'Revenue relevance',
                value: _revenueRelevanceLabel(segment),
              ),
              const SizedBox(height: 10),
              Text(
                _revenueLinkageReason(product, segment),
                style: Theme.of(context).textTheme.bodyMedium,
              ),
            ],
          ),
        ),
      ],
    );
  }

  String _revenueRelevanceLabel(SegmentRecord segment) {
    final percent = segment.revenuePercent;
    if (percent == null) {
      return 'Segment-level proxy';
    }
    if (percent >= 50) {
      return 'High';
    }
    if (percent >= 20) {
      return 'Medium';
    }
    return 'Low';
  }

  String _revenueLinkageReason(ProductRecord product, SegmentRecord segment) {
    final percent = segment.revenuePercent;
    if (percent != null) {
      return '${product.productName} belongs to ${segment.segmentName}, which represents approximately ${percent.round()}% of reported segment-level revenue in the current payload. Exact product-level revenue is not separately disclosed.';
    }
    return '${product.productName} belongs to ${segment.segmentName}. The pipeline retains this as a segment-level revenue proxy rather than pretending a direct product revenue figure exists.';
  }
}

class _ProductMainColumn extends StatelessWidget {
  const _ProductMainColumn({
    required this.payload,
    required this.product,
    required this.segment,
    required this.comparisons,
    required this.rawComparisons,
    required this.onSelectEvidence,
  });

  final DashboardPayload payload;
  final ProductRecord product;
  final SegmentRecord segment;
  final List<ComparisonCard> comparisons;
  final List<ComparisonCard> rawComparisons;
  final ValueChanged<ResearchEvidenceItem> onSelectEvidence;

  @override
  Widget build(BuildContext context) {
    return Column(
      children: <Widget>[
        _ProductSummaryCard(
          payload: payload,
          product: product,
          segment: segment,
          comparisons: comparisons,
          onSelectEvidence: onSelectEvidence,
        ),
        const SizedBox(height: 18),
        _ProductDescriptionGrid(
          payload: payload,
          product: product,
          segment: segment,
        ),
        const SizedBox(height: 18),
        _ComparisonTableCard(
          payload: payload,
          product: product,
          comparisons: comparisons,
        ),
        const SizedBox(height: 18),
        DashboardSectionCard(
          title: 'Comparable products',
          subtitle:
              'These are retained comparable-product records, ranked by confidence and supported with rationale, evidence, and analyst notes.',
          child: comparisons.isEmpty
              ? EmptyStateCard(
                  message: rawComparisons.isEmpty
                      ? 'No retained comparable products for this product yet.'
                      : 'Your current preferences filtered out the retained comparable products.',
                  hint: rawComparisons.isEmpty
                      ? 'This usually means the peer catalog still needs more coverage or the current product has no retained peer mapping yet.'
                      : 'Loosen the confidence threshold or include review candidates to surface more matches.',
                )
              : Column(
                  children: comparisons.map((ComparisonCard comparison) {
                    return Padding(
                      padding: const EdgeInsets.only(bottom: 16),
                      child: _ComparableProductCard(
                        comparison: comparison,
                        payload: payload,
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

class _ProductSummaryCard extends StatelessWidget {
  const _ProductSummaryCard({
    required this.payload,
    required this.product,
    required this.segment,
    required this.comparisons,
    required this.onSelectEvidence,
  });

  final DashboardPayload payload;
  final ProductRecord product;
  final SegmentRecord segment;
  final List<ComparisonCard> comparisons;
  final ValueChanged<ResearchEvidenceItem> onSelectEvidence;

  @override
  Widget build(BuildContext context) {
    final interpretation =
        'These products appear to compete in adjacent or overlapping infrastructure use cases. For investors, the comparison matters because it helps test whether ${payload.companySnapshot.ticker} is benefiting from differentiated product technology, broader market demand, or industry-wide infrastructure upgrade cycles.';

    final evidenceSources = <Widget>[
      ...product.sources.take(2).map((SourceRecord source) {
        return EvidenceChip(
          label: source.title,
          color: AppTheme.seafoam,
          onTap: () {
            onSelectEvidence(
              ResearchEvidenceItem.fromSource(
                source,
                excerpt: product.description,
                supportNote:
                    '${source.title} supports the product description, technology positioning, and deployment context shown for ${product.productName}.',
              ),
            );
          },
        );
      }),
      if (comparisons.isNotEmpty && comparisons.first.evidence.isNotEmpty)
        EvidenceChip(
          label: comparisons.first.evidence.first.sourceTitle,
          color: AppTheme.lagoon,
          onTap: () {
            onSelectEvidence(
              ResearchEvidenceItem.fromEvidence(
                comparisons.first.evidence.first,
                supportNote:
                    'This retrieved claim supports the current top comparable match for ${product.productName}.',
              ),
            );
          },
        ),
    ];

    return DashboardSectionCard(
      title: 'AI interpretation',
      subtitle:
          'The product detail page should explain what the product is, why it matters, how it ties to revenue, and which peer products look genuinely comparable.',
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: <Widget>[
          Text(interpretation, style: Theme.of(context).textTheme.bodyLarge),
          const SizedBox(height: 18),
          Wrap(
            spacing: 12,
            runSpacing: 12,
            children: <Widget>[
              _InsightTag(label: 'Segment', value: product.segmentName),
              _InsightTag(
                label: 'Comparable products',
                value: '${comparisons.length}',
              ),
              _InsightTag(
                label: 'Revenue linkage',
                value: segment.revenuePercent == null
                    ? 'Proxy'
                    : '${segment.revenuePercent!.round()}% segment',
              ),
              _InsightTag(
                label: 'Confidence',
                value: product.sources.length >= 2 ? 'High' : 'Medium',
              ),
            ],
          ),
          const SizedBox(height: 16),
          Wrap(spacing: 10, runSpacing: 10, children: evidenceSources),
        ],
      ),
    );
  }
}

class _ProductDescriptionGrid extends StatelessWidget {
  const _ProductDescriptionGrid({
    required this.payload,
    required this.product,
    required this.segment,
  });

  final DashboardPayload payload;
  final ProductRecord product;
  final SegmentRecord segment;

  @override
  Widget build(BuildContext context) {
    return LayoutBuilder(
      builder: (BuildContext context, BoxConstraints constraints) {
        final isWide = constraints.maxWidth > 900;
        final itemWidth = isWide
            ? (constraints.maxWidth - 32) / 3
            : constraints.maxWidth;
        return Wrap(
          spacing: 16,
          runSpacing: 16,
          children: <Widget>[
            SizedBox(
              width: itemWidth,
              child: _InfoBlock(
                title: 'Product description',
                body: product.description.isNotEmpty
                    ? product.description
                    : 'No structured description was retained for this product yet.',
              ),
            ),
            SizedBox(
              width: itemWidth,
              child: _InfoBlock(
                title: 'Investment relevance',
                body:
                    '${product.productName} belongs to ${segment.segmentName}. It may influence customer adoption across ${product.customerUseCases.take(3).join(', ')} and helps investors understand how product innovation maps to business outcomes.',
              ),
            ),
            SizedBox(
              width: itemWidth,
              child: _InfoBlock(
                title: 'Revenue linkage',
                body: segment.revenuePercent == null
                    ? 'Direct product-level revenue is not separately disclosed. The app keeps this as a segment-level proxy and marks the revenue linkage as inferred rather than directly reported.'
                    : '${segment.segmentName} represents approximately ${segment.revenuePercent!.round()}% of reported segment-level revenue in the current payload, but exact product-level revenue remains undisclosed.',
              ),
            ),
          ],
        );
      },
    );
  }
}

class _ComparisonTableCard extends StatelessWidget {
  const _ComparisonTableCard({
    required this.payload,
    required this.product,
    required this.comparisons,
  });

  final DashboardPayload payload;
  final ProductRecord product;
  final List<ComparisonCard> comparisons;

  @override
  Widget build(BuildContext context) {
    return DashboardSectionCard(
      title: 'Comparison table',
      subtitle:
          'This gives investors a structured way to compare product category, target customers, revenue relevance, technical positioning, and investment implication.',
      child: comparisons.isEmpty
          ? const Text('No comparable products are currently visible.')
          : SingleChildScrollView(
              scrollDirection: Axis.horizontal,
              child: DataTable(
                columnSpacing: 28,
                columns: const <DataColumn>[
                  DataColumn(label: Text('Company')),
                  DataColumn(label: Text('Product')),
                  DataColumn(label: Text('Match type')),
                  DataColumn(label: Text('Confidence')),
                  DataColumn(label: Text('Investor implication')),
                ],
                rows: comparisons.take(5).map((ComparisonCard comparison) {
                  final peerCompany = payload.eligiblePeerCompanyById(
                    comparison.peerCompanyId,
                  );
                  final peerProduct = payload.peerProductById(
                    comparison.peerCompanyId,
                    comparison.peerProductId,
                  );
                  return DataRow(
                    cells: <DataCell>[
                      DataCell(
                        Text(peerCompany?.ticker ?? comparison.peerCompanyId),
                      ),
                      DataCell(
                        Text(
                          peerProduct?.productName ?? comparison.peerProductId,
                        ),
                      ),
                      DataCell(Text(comparison.matchType.replaceAll('_', ' '))),
                      DataCell(
                        Text('${(comparison.confidenceScore * 100).round()}%'),
                      ),
                      DataCell(
                        SizedBox(
                          width: 320,
                          child: Text(
                            comparison.analystNote.isNotEmpty
                                ? comparison.analystNote
                                : comparison.rationale.join(' '),
                            maxLines: 2,
                            overflow: TextOverflow.ellipsis,
                          ),
                        ),
                      ),
                    ],
                  );
                }).toList(),
              ),
            ),
    );
  }
}

class _ComparableProductCard extends StatelessWidget {
  const _ComparableProductCard({
    required this.comparison,
    required this.payload,
    required this.onSelectEvidence,
  });

  final ComparisonCard comparison;
  final DashboardPayload payload;
  final ValueChanged<ResearchEvidenceItem> onSelectEvidence;

  @override
  Widget build(BuildContext context) {
    final peerCompany = payload.eligiblePeerCompanyById(
      comparison.peerCompanyId,
    );
    final peerProduct = payload.peerProductById(
      comparison.peerCompanyId,
      comparison.peerProductId,
    );
    final evidenceText = comparison.evidence.isNotEmpty
        ? comparison.evidence.first.claim
        : comparison.rationale.join(' ');

    return Container(
      padding: const EdgeInsets.all(22),
      decoration: BoxDecoration(
        color: AppTheme.parchment.withValues(alpha: 0.96),
        borderRadius: BorderRadius.circular(26),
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
            spacing: 16,
            runSpacing: 14,
            alignment: WrapAlignment.spaceBetween,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: <Widget>[
              ConstrainedBox(
                constraints: const BoxConstraints(maxWidth: 680),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: <Widget>[
                    Text(
                      peerProduct?.productName ?? comparison.peerProductId,
                      style: Theme.of(context).textTheme.headlineSmall,
                    ),
                    const SizedBox(height: 6),
                    Text(
                      '${peerCompany?.name ?? comparison.peerCompanyId} ${peerCompany?.ticker ?? ''}'
                          .trim(),
                      style: Theme.of(context).textTheme.bodyLarge,
                    ),
                    const SizedBox(height: 12),
                    Wrap(
                      spacing: 8,
                      runSpacing: 8,
                      children: <Widget>[
                        PillTag(
                          label: comparison.matchType
                              .replaceAll('_', ' ')
                              .toUpperCase(),
                          color:
                              comparison.matchType.toLowerCase().contains(
                                'functional',
                              )
                              ? AppTheme.lagoon
                              : AppTheme.amber,
                        ),
                        PillTag(
                          label: comparison.confidenceLabel.toUpperCase(),
                          color: comparison.confidenceScore >= 0.8
                              ? AppTheme.seafoam
                              : comparison.confidenceScore >= 0.6
                              ? AppTheme.amber
                              : AppTheme.terracotta,
                        ),
                        PillTag(
                          label: comparison.status
                              .replaceAll('_', ' ')
                              .toUpperCase(),
                          color:
                              comparison.status.toLowerCase().contains('review')
                              ? AppTheme.border
                              : AppTheme.lagoon,
                        ),
                      ],
                    ),
                  ],
                ),
              ),
              _SimilarityBadge(comparison: comparison),
            ],
          ),
          const SizedBox(height: 18),
          LayoutBuilder(
            builder: (BuildContext context, BoxConstraints constraints) {
              final isWide = constraints.maxWidth > 940;
              final width = isWide
                  ? (constraints.maxWidth - 16) / 2
                  : constraints.maxWidth;
              return Wrap(
                spacing: 16,
                runSpacing: 16,
                children: <Widget>[
                  SizedBox(
                    width: width,
                    child: _InfoBlock(
                      title: 'Evidence basis',
                      body: evidenceText,
                    ),
                  ),
                  SizedBox(
                    width: width,
                    child: _InfoBlock(
                      title: 'Analyst note',
                      body: comparison.analystNote.isNotEmpty
                          ? comparison.analystNote
                          : comparison.rationale.join(' '),
                    ),
                  ),
                ],
              );
            },
          ),
          const SizedBox(height: 16),
          if (comparison.evidence.isNotEmpty)
            Wrap(
              spacing: 10,
              runSpacing: 10,
              children: comparison.evidence.take(3).map((
                EvidenceRecord evidence,
              ) {
                return EvidenceChip(
                  label: evidence.sourceTitle,
                  onTap: () {
                    onSelectEvidence(
                      ResearchEvidenceItem.fromEvidence(
                        evidence,
                        supportNote:
                            'This retrieved claim supports the comparable match between ${payload.anchorProductName(comparison.anchorProductId)} and ${peerProduct?.productName ?? comparison.peerProductId}.',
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
}

class _ProductHeadlineBoard extends StatelessWidget {
  const _ProductHeadlineBoard({
    required this.comparisons,
    required this.product,
  });

  final List<ComparisonCard> comparisons;
  final ProductRecord product;

  @override
  Widget build(BuildContext context) {
    final strong = comparisons
        .where((ComparisonCard item) => item.confidenceScore >= 0.85)
        .length;
    final functional = comparisons
        .where(
          (ComparisonCard item) =>
              item.matchType.toLowerCase().contains('functional'),
        )
        .length;
    final tentative = comparisons
        .where((ComparisonCard item) => item.confidenceScore < 0.7)
        .length;

    return ConstrainedBox(
      constraints: const BoxConstraints(maxWidth: 500),
      child: Wrap(
        spacing: 12,
        runSpacing: 12,
        children: <Widget>[
          _HeadlineMetric(
            label: 'Product sources',
            value: '${product.sources.length}',
          ),
          _HeadlineMetric(
            label: 'Strong matches',
            value: '$strong',
            accent: AppTheme.lagoon,
          ),
          _HeadlineMetric(
            label: 'Functional matches',
            value: '$functional',
            accent: AppTheme.seafoam,
          ),
          _HeadlineMetric(
            label: 'Tentative',
            value: '$tentative',
            accent: AppTheme.amber,
          ),
        ],
      ),
    );
  }
}

class _HeadlineMetric extends StatelessWidget {
  const _HeadlineMetric({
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
      width: 160,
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

class _InsightTag extends StatelessWidget {
  const _InsightTag({required this.label, required this.value});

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
          Text(value, style: Theme.of(context).textTheme.titleMedium),
        ],
      ),
    );
  }
}

class _InfoBlock extends StatelessWidget {
  const _InfoBlock({required this.title, required this.body});

  final String title;
  final String body;

  @override
  Widget build(BuildContext context) {
    return Container(
      width: double.infinity,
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
          Text(body, style: Theme.of(context).textTheme.bodyMedium),
        ],
      ),
    );
  }
}

class _SimilarityBadge extends StatelessWidget {
  const _SimilarityBadge({required this.comparison});

  final ComparisonCard comparison;

  @override
  Widget build(BuildContext context) {
    return Container(
      width: 170,
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: AppTheme.paper.withValues(alpha: 0.92),
        borderRadius: BorderRadius.circular(20),
        border: Border.all(color: AppTheme.border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.end,
        children: <Widget>[
          Text(
            'SIMILARITY SCORE',
            style: Theme.of(context).textTheme.labelMedium,
          ),
          const SizedBox(height: 8),
          Text(
            '${(comparison.confidenceScore * 100).round()}%',
            style: Theme.of(
              context,
            ).textTheme.displaySmall?.copyWith(color: AppTheme.lagoon),
          ),
          const SizedBox(height: 8),
          LinearProgressIndicator(
            value: comparison.confidenceScore,
            minHeight: 8,
            backgroundColor: AppTheme.border.withValues(alpha: 0.8),
            valueColor: const AlwaysStoppedAnimation<Color>(AppTheme.lagoon),
          ),
        ],
      ),
    );
  }
}
