import 'package:flutter/material.dart';

import '../models/dashboard_payload.dart';
import '../theme/app_theme.dart';
import '../widgets/dashboard_components.dart';

class OverviewScreen extends StatelessWidget {
  const OverviewScreen({super.key, required this.payload});

  final DashboardPayload payload;

  @override
  Widget build(BuildContext context) {
    final snapshot = payload.companySnapshot;
    final spotlight = payload.spotlightComparison();
    final topProducts = <ProductRecord>[...snapshot.products]
      ..sort(
        (ProductRecord a, ProductRecord b) =>
            b.topMatchCount.compareTo(a.topMatchCount),
      );

    return ListView(
      padding: const EdgeInsets.fromLTRB(24, 12, 24, 28),
      children: <Widget>[
        PageIntro(
          eyebrow: 'Anchor Company',
          title: '${snapshot.name} extraction dashboard',
          subtitle:
              'This front-end reads the app-ready payload from the pipeline and turns it into a usable company-comparison workspace.',
          trailing: Wrap(
            spacing: 10,
            runSpacing: 10,
            children: <Widget>[
              PillTag(label: snapshot.ticker, color: AppTheme.seafoam),
              PillTag(
                label: snapshot.internalProfile.profileLabel,
                color: AppTheme.amber,
              ),
              StatusBadge(label: snapshot.routingDecision.supportLevel),
            ],
          ),
        ),
        const SizedBox(height: 18),
        DashboardSectionCard(
          title: 'Company snapshot',
          subtitle:
              'A source-backed summary that the rest of the comparison workflow can build on.',
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: <Widget>[
              Text(
                snapshot.description,
                style: Theme.of(context).textTheme.bodyLarge,
              ),
              const SizedBox(height: 18),
              Wrap(
                spacing: 14,
                runSpacing: 14,
                children: <Widget>[
                  SizedBox(
                    width: 220,
                    child: MetricCard(
                      label: 'Segments extracted',
                      value: '${snapshot.segmentCount}',
                      detail: 'Mapped into the anchor schema.',
                    ),
                  ),
                  SizedBox(
                    width: 220,
                    child: MetricCard(
                      label: 'Products extracted',
                      value: '${snapshot.productCount}',
                      detail: 'Ready for comparable matching.',
                      accent: AppTheme.seafoam,
                    ),
                  ),
                  SizedBox(
                    width: 220,
                    child: MetricCard(
                      label: 'Eligible public peers',
                      value: '${payload.peerUniverse.eligibleCompanyCount}',
                      detail: 'Filtered to currently public companies.',
                      accent: AppTheme.amber,
                    ),
                  ),
                  SizedBox(
                    width: 220,
                    child: MetricCard(
                      label: 'Comparisons generated',
                      value: '${payload.comparisonHub.comparisonCount}',
                      detail: 'Structured matches in the current hub.',
                      accent: AppTheme.terracotta,
                    ),
                  ),
                ],
              ),
            ],
          ),
        ),
        const SizedBox(height: 18),
        Wrap(
          spacing: 18,
          runSpacing: 18,
          children: <Widget>[
            SizedBox(
              width: 420,
              child: DashboardSectionCard(
                title: 'Official classification',
                subtitle:
                    'Standard taxonomy and routing metadata kept separate from the internal profile.',
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: <Widget>[
                    DataPoint(
                      label: snapshot.officialClassification.standardName,
                      value:
                          '${snapshot.officialClassification.code} • ${snapshot.officialClassification.label}',
                    ),
                    const SizedBox(height: 10),
                    DataPoint(
                      label: 'Standard version',
                      value: snapshot.officialClassification.standardVersion,
                    ),
                    const SizedBox(height: 10),
                    DataPoint(
                      label: 'Source type',
                      value: snapshot.officialClassification.sourceType,
                    ),
                    const SizedBox(height: 12),
                    Wrap(
                      spacing: 8,
                      runSpacing: 8,
                      children: <Widget>[
                        PillTag(
                          label: snapshot.officialClassification.levelName,
                          color: AppTheme.seafoam,
                        ),
                        if (snapshot.officialClassification.isPrimary)
                          const PillTag(
                            label: 'primary classification',
                            color: AppTheme.amber,
                          ),
                      ],
                    ),
                  ],
                ),
              ),
            ),
            SizedBox(
              width: 420,
              child: DashboardSectionCard(
                title: 'Routing decision',
                subtitle:
                    'The app can show exactly why the extraction profile was chosen, instead of hiding that logic.',
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: <Widget>[
                    Wrap(
                      spacing: 8,
                      runSpacing: 8,
                      children: <Widget>[
                        StatusBadge(
                          label: snapshot.routingDecision.supportLevel,
                        ),
                        ConfidenceBadge(
                          label: snapshot.routingDecision.confidenceLabel,
                          score:
                              snapshot.routingDecision.confidenceLabel == 'high'
                              ? 0.9
                              : 0.6,
                        ),
                      ],
                    ),
                    const SizedBox(height: 12),
                    DataPoint(
                      label: 'Profile',
                      value: snapshot.routingDecision.profileLabel,
                    ),
                    const SizedBox(height: 10),
                    DataPoint(
                      label: 'Routing mode',
                      value: snapshot.routingDecision.routingMode,
                    ),
                    const SizedBox(height: 10),
                    DataPoint(
                      label: 'Matched rule',
                      value: snapshot.routingDecision.matchedRule,
                    ),
                    const SizedBox(height: 16),
                    BulletList(items: snapshot.routingDecision.notes),
                  ],
                ),
              ),
            ),
          ],
        ),
        const SizedBox(height: 18),
        DashboardSectionCard(
          title: 'Segment map',
          subtitle:
              'These cards show how the anchor company was turned into structured business areas before product matching.',
          child: Wrap(
            spacing: 16,
            runSpacing: 16,
            children: snapshot.segments
                .map(
                  (SegmentRecord segment) => SizedBox(
                    width: 330,
                    child: Container(
                      padding: const EdgeInsets.all(18),
                      decoration: BoxDecoration(
                        color: AppTheme.parchment,
                        borderRadius: BorderRadius.circular(22),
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
                            segment.description,
                            style: Theme.of(context).textTheme.bodyMedium,
                          ),
                          const SizedBox(height: 14),
                          DataPoint(
                            label: 'Products',
                            value: '${segment.productCount}',
                          ),
                          const SizedBox(height: 12),
                          TagList(
                            tags: segment.products
                                .map((ProductRef ref) => ref.productName)
                                .toList(),
                          ),
                        ],
                      ),
                    ),
                  ),
                )
                .toList(),
          ),
        ),
        const SizedBox(height: 18),
        DashboardSectionCard(
          title: 'Product extraction highlights',
          subtitle:
              'The strongest products bubble up first so the review app can stay focused on high-value comparisons.',
          child: Wrap(
            spacing: 16,
            runSpacing: 16,
            children: topProducts.take(4).map((ProductRecord product) {
              return SizedBox(
                width: 340,
                child: Container(
                  padding: const EdgeInsets.all(18),
                  decoration: BoxDecoration(
                    borderRadius: BorderRadius.circular(22),
                    border: Border.all(color: AppTheme.border),
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: <Widget>[
                      Text(
                        product.productName,
                        style: Theme.of(context).textTheme.titleLarge,
                      ),
                      const SizedBox(height: 6),
                      Text(
                        '${product.productFamily} • ${product.segmentName}',
                        style: Theme.of(context).textTheme.bodyMedium,
                      ),
                      const SizedBox(height: 10),
                      Text(
                        product.description,
                        style: Theme.of(context).textTheme.bodyMedium,
                      ),
                      const SizedBox(height: 14),
                      Wrap(
                        spacing: 8,
                        runSpacing: 8,
                        children: <Widget>[
                          PillTag(
                            label: '${product.topMatchCount} top matches',
                            color: AppTheme.amber,
                          ),
                        ],
                      ),
                      const SizedBox(height: 12),
                      TagList(tags: product.technologyTags, limit: 5),
                    ],
                  ),
                ),
              );
            }).toList(),
          ),
        ),
        if (spotlight != null) ...<Widget>[
          const SizedBox(height: 18),
          DashboardSectionCard(
            title: 'Sample pipeline walkthrough',
            subtitle:
                'This is a concrete match you can demo live to explain how the whole workflow moves from extraction to evidence-backed comparison.',
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: <Widget>[
                Wrap(
                  spacing: 14,
                  runSpacing: 14,
                  children: <Widget>[
                    _ProcessStep(
                      number: '1',
                      title: 'Route the company',
                      detail:
                          'Ciena is mapped to the networking / telecom infrastructure vertical using official classification.',
                    ),
                    _ProcessStep(
                      number: '2',
                      title: 'Extract the anchor product',
                      detail: payload.anchorProductName(
                        spotlight.anchorProductId,
                      ),
                    ),
                    _ProcessStep(
                      number: '3',
                      title: 'Filter public peers',
                      detail:
                          '${payload.peerUniverse.eligibleCompanyCount} eligible peers remain after the public-company gate.',
                    ),
                    _ProcessStep(
                      number: '4',
                      title: 'Build the product match',
                      detail:
                          '${payload.peerCompanyName(spotlight.peerCompanyId)} / ${payload.peerProductName(spotlight.peerCompanyId, spotlight.peerProductId)}',
                    ),
                    _ProcessStep(
                      number: '5',
                      title: 'Keep the evidence',
                      detail:
                          '${spotlight.evidence.length} source-backed evidence items retained for analyst review.',
                    ),
                  ],
                ),
                const SizedBox(height: 18),
                ComparisonInsightCard(
                  title:
                      '${payload.anchorProductName(spotlight.anchorProductId)} → ${payload.peerCompanyName(spotlight.peerCompanyId)} / ${payload.peerProductName(spotlight.peerCompanyId, spotlight.peerProductId)}',
                  subtitle:
                      'A sample comparison path already surfaced in the current payload.',
                  status: spotlight.status,
                  matchType: spotlight.matchType,
                  confidenceLabel: spotlight.confidenceLabel,
                  confidenceScore: spotlight.confidenceScore,
                  relevanceScore: spotlight.overallRelevanceScore,
                  rationale: spotlight.rationale,
                  analystNote: spotlight.analystNote,
                  evidence: spotlight.evidence,
                ),
              ],
            ),
          ),
        ],
      ],
    );
  }
}

class _ProcessStep extends StatelessWidget {
  const _ProcessStep({
    required this.number,
    required this.title,
    required this.detail,
  });

  final String number;
  final String title;
  final String detail;

  @override
  Widget build(BuildContext context) {
    return SizedBox(
      width: 210,
      child: Container(
        padding: const EdgeInsets.all(18),
        decoration: BoxDecoration(
          color: AppTheme.seafoam.withValues(alpha: 0.12),
          borderRadius: BorderRadius.circular(22),
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: <Widget>[
            PillTag(label: 'Step $number', color: AppTheme.amber),
            const SizedBox(height: 12),
            Text(title, style: Theme.of(context).textTheme.titleMedium),
            const SizedBox(height: 8),
            Text(detail, style: Theme.of(context).textTheme.bodyMedium),
          ],
        ),
      ),
    );
  }
}
