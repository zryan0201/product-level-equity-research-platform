class DashboardPayload {
  DashboardPayload({
    required this.generatedAt,
    required this.payloadVersion,
    required this.appKind,
    required this.anchorCompanyId,
    required this.anchorCompanyName,
    required this.companySnapshot,
    required this.peerUniverse,
    required this.comparisonHub,
    required this.reviewQueue,
    required this.sourceIndex,
    required this.methodology,
  });

  final String generatedAt;
  final String payloadVersion;
  final String appKind;
  final String anchorCompanyId;
  final String anchorCompanyName;
  final CompanySnapshot companySnapshot;
  final PeerUniverse peerUniverse;
  final ComparisonHub comparisonHub;
  final ReviewQueue reviewQueue;
  final List<SourceRecord> sourceIndex;
  final Methodology methodology;

  ProductRecord? anchorProductById(String productId) {
    for (final product in companySnapshot.products) {
      if (product.productId == productId) {
        return product;
      }
    }
    return null;
  }

  EligiblePeerCompany? eligiblePeerCompanyById(String peerCompanyId) {
    for (final company in peerUniverse.eligibleCompanies) {
      if (company.peerCompanyId == peerCompanyId) {
        return company;
      }
    }
    return null;
  }

  ExcludedPeerCompany? excludedPeerCompanyById(String peerCompanyId) {
    for (final company in peerUniverse.excludedCompanies) {
      if (company.peerCompanyId == peerCompanyId) {
        return company;
      }
    }
    return null;
  }

  PeerProductBrief? peerProductById(String peerCompanyId, String productId) {
    final company = eligiblePeerCompanyById(peerCompanyId);
    if (company == null) {
      return null;
    }
    for (final product in company.products) {
      if (product.productId == productId) {
        return product;
      }
    }
    return null;
  }

  String anchorProductName(String productId) {
    return anchorProductById(productId)?.productName ?? productId;
  }

  String peerCompanyName(String peerCompanyId) {
    return eligiblePeerCompanyById(peerCompanyId)?.name ??
        excludedPeerCompanyById(peerCompanyId)?.name ??
        peerCompanyId;
  }

  String peerProductName(String peerCompanyId, String productId) {
    return peerProductById(peerCompanyId, productId)?.productName ?? productId;
  }

  ComparisonCard? spotlightComparison() {
    if (comparisonHub.topComparisons.isEmpty) {
      return null;
    }
    return comparisonHub.topComparisons.first;
  }

  factory DashboardPayload.fromJson(Map<String, dynamic> json) {
    return DashboardPayload(
      generatedAt: json.string('generated_at'),
      payloadVersion: json.string('payload_version'),
      appKind: json.string('app_kind'),
      anchorCompanyId: json.string('anchor_company_id'),
      anchorCompanyName: json.string('anchor_company_name'),
      companySnapshot: CompanySnapshot.fromJson(
        json.object('company_snapshot'),
      ),
      peerUniverse: PeerUniverse.fromJson(json.object('peer_universe')),
      comparisonHub: ComparisonHub.fromJson(json.object('comparison_hub')),
      reviewQueue: ReviewQueue.fromJson(json.object('review_queue')),
      sourceIndex: json
          .list('source_index')
          .map(SourceRecord.fromJson)
          .toList(),
      methodology: Methodology.fromJson(json.object('methodology')),
    );
  }
}

class CompanySnapshot {
  CompanySnapshot({
    required this.companyId,
    required this.name,
    required this.ticker,
    required this.description,
    required this.officialClassification,
    required this.internalProfile,
    required this.routingDecision,
    required this.segmentCount,
    required this.productCount,
    required this.segments,
    required this.products,
    required this.sources,
  });

  final String companyId;
  final String name;
  final String ticker;
  final String description;
  final ClassificationRecord officialClassification;
  final InternalProfile internalProfile;
  final RoutingDecision routingDecision;
  final int segmentCount;
  final int productCount;
  final List<SegmentRecord> segments;
  final List<ProductRecord> products;
  final List<SourceRecord> sources;

  factory CompanySnapshot.fromJson(Map<String, dynamic> json) {
    return CompanySnapshot(
      companyId: json.string('company_id'),
      name: json.string('name'),
      ticker: json.string('ticker'),
      description: json.string('description'),
      officialClassification: ClassificationRecord.fromJson(
        json.object('official_classification'),
      ),
      internalProfile: InternalProfile.fromJson(
        json.object('internal_profile'),
      ),
      routingDecision: RoutingDecision.fromJson(
        json.object('routing_decision'),
      ),
      segmentCount: json.intValue('segment_count'),
      productCount: json.intValue('product_count'),
      segments: json.list('segments').map(SegmentRecord.fromJson).toList(),
      products: json.list('products').map(ProductRecord.fromJson).toList(),
      sources: json.list('sources').map(SourceRecord.fromJson).toList(),
    );
  }
}

class ClassificationRecord {
  ClassificationRecord({
    required this.standardName,
    required this.standardVersion,
    required this.code,
    required this.label,
    required this.levelName,
    required this.source,
    required this.sourceType,
    required this.isPrimary,
  });

  final String standardName;
  final String standardVersion;
  final String code;
  final String label;
  final String levelName;
  final String source;
  final String sourceType;
  final bool isPrimary;

  factory ClassificationRecord.fromJson(Map<String, dynamic> json) {
    return ClassificationRecord(
      standardName: json.string('standard_name'),
      standardVersion: json.string('standard_version'),
      code: json.string('code'),
      label: json.string('label'),
      levelName: json.string('level_name'),
      source: json.string('source'),
      sourceType: json.string('source_type'),
      isPrimary: json.boolValue('is_primary'),
    );
  }
}

class InternalProfile {
  InternalProfile({
    required this.profileName,
    required this.profileLabel,
    required this.classificationRole,
    required this.source,
  });

  final String profileName;
  final String profileLabel;
  final String classificationRole;
  final String source;

  factory InternalProfile.fromJson(Map<String, dynamic> json) {
    return InternalProfile(
      profileName: json.string('profile_name'),
      profileLabel: json.string('profile_label'),
      classificationRole: json.string('classification_role'),
      source: json.string('source'),
    );
  }
}

class RoutingDecision {
  RoutingDecision({
    required this.profileName,
    required this.profileLabel,
    required this.supportLevel,
    required this.routingMode,
    required this.confidenceLabel,
    required this.matchedStandardName,
    required this.matchedStandardCode,
    required this.matchedStandardLabel,
    required this.matchedRule,
    required this.notes,
  });

  final String profileName;
  final String profileLabel;
  final String supportLevel;
  final String routingMode;
  final String confidenceLabel;
  final String matchedStandardName;
  final String matchedStandardCode;
  final String matchedStandardLabel;
  final String matchedRule;
  final List<String> notes;

  factory RoutingDecision.fromJson(Map<String, dynamic> json) {
    return RoutingDecision(
      profileName: json.string('profile_name'),
      profileLabel: json.string('profile_label'),
      supportLevel: json.string('support_level'),
      routingMode: json.string('routing_mode'),
      confidenceLabel: json.string('confidence_label'),
      matchedStandardName: json.string('matched_standard_name'),
      matchedStandardCode: json.string('matched_standard_code'),
      matchedStandardLabel: json.string('matched_standard_label'),
      matchedRule: json.string('matched_rule'),
      notes: json.stringList('notes'),
    );
  }
}

class SegmentRecord {
  SegmentRecord({
    required this.segmentId,
    required this.segmentName,
    required this.description,
    required this.revenuePercent,
    required this.productCount,
    required this.products,
  });

  final String segmentId;
  final String segmentName;
  final String description;
  final double? revenuePercent;
  final int productCount;
  final List<ProductRef> products;

  factory SegmentRecord.fromJson(Map<String, dynamic> json) {
    return SegmentRecord(
      segmentId: json.string('segment_id'),
      segmentName: json.string('segment_name'),
      description: json.string('description'),
      revenuePercent: json.doubleOrNull('revenue_percent'),
      productCount: json.intValue('product_count'),
      products: json.list('products').map(ProductRef.fromJson).toList(),
    );
  }
}

class ProductRef {
  ProductRef({
    required this.productId,
    required this.productName,
    required this.topMatchCount,
  });

  final String productId;
  final String productName;
  final int topMatchCount;

  factory ProductRef.fromJson(Map<String, dynamic> json) {
    return ProductRef(
      productId: json.string('product_id'),
      productName: json.string('product_name'),
      topMatchCount: json.intValue('top_match_count'),
    );
  }
}

class ProductRecord {
  ProductRecord({
    required this.productId,
    required this.productName,
    required this.productFamily,
    required this.segmentId,
    required this.segmentName,
    required this.description,
    required this.technologyTags,
    required this.deploymentContext,
    required this.customerUseCases,
    required this.importanceNote,
    required this.topMatchCount,
    required this.topMatches,
    required this.sources,
  });

  final String productId;
  final String productName;
  final String productFamily;
  final String segmentId;
  final String segmentName;
  final String description;
  final List<String> technologyTags;
  final List<String> deploymentContext;
  final List<String> customerUseCases;
  final String importanceNote;
  final int topMatchCount;
  final List<MatchChip> topMatches;
  final List<SourceRecord> sources;

  factory ProductRecord.fromJson(Map<String, dynamic> json) {
    return ProductRecord(
      productId: json.string('product_id'),
      productName: json.string('product_name'),
      productFamily: json.string('product_family'),
      segmentId: json.string('segment_id'),
      segmentName: json.string('segment_name'),
      description: json.string('description'),
      technologyTags: json.stringList('technology_tags'),
      deploymentContext: json.stringList('deployment_context'),
      customerUseCases: json.stringList('customer_use_cases'),
      importanceNote: json.string('importance_note'),
      topMatchCount: json.intValue('top_match_count'),
      topMatches: json.list('top_matches').map(MatchChip.fromJson).toList(),
      sources: json.list('sources').map(SourceRecord.fromJson).toList(),
    );
  }
}

class PeerUniverse {
  PeerUniverse({
    required this.verificationEnabled,
    required this.comparableUniverseRule,
    required this.eligibleCompanyCount,
    required this.excludedCompanyCount,
    required this.rankedCompanies,
    required this.eligibleCompanies,
    required this.excludedCompanies,
  });

  final bool verificationEnabled;
  final String comparableUniverseRule;
  final int eligibleCompanyCount;
  final int excludedCompanyCount;
  final List<RankedPeer> rankedCompanies;
  final List<EligiblePeerCompany> eligibleCompanies;
  final List<ExcludedPeerCompany> excludedCompanies;

  factory PeerUniverse.fromJson(Map<String, dynamic> json) {
    return PeerUniverse(
      verificationEnabled: json.boolValue('verification_enabled'),
      comparableUniverseRule: json.string('comparable_universe_rule'),
      eligibleCompanyCount: json.intValue('eligible_company_count'),
      excludedCompanyCount: json.intValue('excluded_company_count'),
      rankedCompanies: json
          .list('ranked_companies')
          .map(RankedPeer.fromJson)
          .toList(),
      eligibleCompanies: json
          .list('eligible_companies')
          .map(EligiblePeerCompany.fromJson)
          .toList(),
      excludedCompanies: json
          .list('excluded_companies')
          .map(ExcludedPeerCompany.fromJson)
          .toList(),
    );
  }
}

class RankedPeer {
  RankedPeer({
    required this.peerCompanyId,
    required this.peerCompanyName,
    required this.matchedProductCount,
    required this.averageConfidenceScore,
    required this.peerRankScore,
  });

  final String peerCompanyId;
  final String peerCompanyName;
  final int matchedProductCount;
  final double peerRankScore;
  final double averageConfidenceScore;

  factory RankedPeer.fromJson(Map<String, dynamic> json) {
    return RankedPeer(
      peerCompanyId: json.string('peer_company_id'),
      peerCompanyName: json.string('peer_company_name'),
      matchedProductCount: json.intValue('matched_product_count'),
      averageConfidenceScore: json.doubleValue('average_confidence_score'),
      peerRankScore: json.doubleValue('peer_rank_score'),
    );
  }
}

class EligiblePeerCompany {
  EligiblePeerCompany({
    required this.peerCompanyId,
    required this.name,
    required this.ticker,
    required this.exchange,
    required this.description,
    required this.primaryMarketFocus,
    required this.matchedProductCount,
    required this.peerRankScore,
    required this.averageConfidenceScore,
    required this.topMatches,
    required this.products,
  });

  final String peerCompanyId;
  final String name;
  final String ticker;
  final String exchange;
  final String description;
  final List<String> primaryMarketFocus;
  final int matchedProductCount;
  final double? peerRankScore;
  final double? averageConfidenceScore;
  final List<MatchChip> topMatches;
  final List<PeerProductBrief> products;

  factory EligiblePeerCompany.fromJson(Map<String, dynamic> json) {
    return EligiblePeerCompany(
      peerCompanyId: json.string('peer_company_id'),
      name: json.string('name'),
      ticker: json.string('ticker'),
      exchange: json.string('exchange'),
      description: json.string('description'),
      primaryMarketFocus: json.stringList('primary_market_focus'),
      matchedProductCount: json.intValue('matched_product_count'),
      peerRankScore: json.doubleOrNull('peer_rank_score'),
      averageConfidenceScore: json.doubleOrNull('average_confidence_score'),
      topMatches: json.list('top_matches').map(MatchChip.fromJson).toList(),
      products: json.list('products').map(PeerProductBrief.fromJson).toList(),
    );
  }
}

class ExcludedPeerCompany {
  ExcludedPeerCompany({
    required this.peerCompanyId,
    required this.name,
    required this.ticker,
    required this.exchange,
    required this.companyStatus,
    required this.exclusionReasons,
  });

  final String peerCompanyId;
  final String name;
  final String ticker;
  final String exchange;
  final String companyStatus;
  final List<String> exclusionReasons;

  factory ExcludedPeerCompany.fromJson(Map<String, dynamic> json) {
    return ExcludedPeerCompany(
      peerCompanyId: json.string('peer_company_id'),
      name: json.string('name'),
      ticker: json.string('ticker'),
      exchange: json.string('exchange'),
      companyStatus: json.string('company_status'),
      exclusionReasons: json.stringList('exclusion_reasons'),
    );
  }
}

class PeerProductBrief {
  PeerProductBrief({
    required this.productId,
    required this.productName,
    required this.productFamily,
    required this.technologyTags,
    required this.deploymentContext,
  });

  final String productId;
  final String productName;
  final String productFamily;
  final List<String> technologyTags;
  final List<String> deploymentContext;

  factory PeerProductBrief.fromJson(Map<String, dynamic> json) {
    return PeerProductBrief(
      productId: json.string('product_id'),
      productName: json.string('product_name'),
      productFamily: json.string('product_family'),
      technologyTags: json.stringList('technology_tags'),
      deploymentContext: json.stringList('deployment_context'),
    );
  }
}

class ComparisonHub {
  ComparisonHub({
    required this.comparisonCount,
    required this.statusCounts,
    required this.confidenceCounts,
    required this.matchTypeCounts,
    required this.topComparisons,
    required this.byAnchorProduct,
  });

  final int comparisonCount;
  final Map<String, int> statusCounts;
  final Map<String, int> confidenceCounts;
  final Map<String, int> matchTypeCounts;
  final List<ComparisonCard> topComparisons;
  final List<AnchorComparisonGroup> byAnchorProduct;

  factory ComparisonHub.fromJson(Map<String, dynamic> json) {
    return ComparisonHub(
      comparisonCount: json.intValue('comparison_count'),
      statusCounts: json.intMap('status_counts'),
      confidenceCounts: json.intMap('confidence_counts'),
      matchTypeCounts: json.intMap('match_type_counts'),
      topComparisons: json
          .list('top_comparisons')
          .map(ComparisonCard.fromJson)
          .toList(),
      byAnchorProduct: json
          .list('by_anchor_product')
          .map(AnchorComparisonGroup.fromJson)
          .toList(),
    );
  }
}

class AnchorComparisonGroup {
  AnchorComparisonGroup({
    required this.anchorProductId,
    required this.anchorProductName,
    required this.segmentName,
    required this.matchCount,
    required this.topMatches,
  });

  final String anchorProductId;
  final String anchorProductName;
  final String segmentName;
  final int matchCount;
  final List<ComparisonCard> topMatches;

  factory AnchorComparisonGroup.fromJson(Map<String, dynamic> json) {
    return AnchorComparisonGroup(
      anchorProductId: json.string('anchor_product_id'),
      anchorProductName: json.string('anchor_product_name'),
      segmentName: json.string('segment_name'),
      matchCount: json.intValue('match_count'),
      topMatches: json
          .list('top_matches')
          .map(ComparisonCard.fromJson)
          .toList(),
    );
  }
}

class ComparisonCard {
  ComparisonCard({
    required this.comparisonId,
    required this.status,
    required this.matchType,
    required this.confidenceLabel,
    required this.confidenceScore,
    required this.overallRelevanceScore,
    required this.anchorProductId,
    required this.peerCompanyId,
    required this.peerProductId,
    required this.rationale,
    required this.analystNote,
    required this.evidence,
  });

  final String comparisonId;
  final String status;
  final String matchType;
  final String confidenceLabel;
  final double confidenceScore;
  final double overallRelevanceScore;
  final String anchorProductId;
  final String peerCompanyId;
  final String peerProductId;
  final List<String> rationale;
  final String analystNote;
  final List<EvidenceRecord> evidence;

  factory ComparisonCard.fromJson(Map<String, dynamic> json) {
    return ComparisonCard(
      comparisonId: json.string('comparison_id'),
      status: json.string('status'),
      matchType: json.string('match_type'),
      confidenceLabel: json.string('confidence_label'),
      confidenceScore: json.doubleValue('confidence_score'),
      overallRelevanceScore: json.doubleValue('overall_relevance_score'),
      anchorProductId: json.string('anchor_product_id'),
      peerCompanyId: json.string('peer_company_id'),
      peerProductId: json.string('peer_product_id'),
      rationale: json.stringList('rationale'),
      analystNote: json.string('analyst_note'),
      evidence: json.list('evidence').map(EvidenceRecord.fromJson).toList(),
    );
  }
}

class ReviewQueue {
  ReviewQueue({
    required this.candidateForReviewCount,
    required this.needsReviewCount,
    required this.candidateForReview,
    required this.needsReview,
  });

  final int candidateForReviewCount;
  final int needsReviewCount;
  final List<ReviewComparisonItem> candidateForReview;
  final List<ReviewComparisonItem> needsReview;

  factory ReviewQueue.fromJson(Map<String, dynamic> json) {
    return ReviewQueue(
      candidateForReviewCount: json.intValue('candidate_for_review_count'),
      needsReviewCount: json.intValue('needs_review_count'),
      candidateForReview: json
          .list('candidate_for_review')
          .map(ReviewComparisonItem.fromJson)
          .toList(),
      needsReview: json
          .list('needs_review')
          .map(ReviewComparisonItem.fromJson)
          .toList(),
    );
  }
}

class ReviewComparisonItem {
  ReviewComparisonItem({
    required this.comparisonId,
    required this.status,
    required this.confidenceLabel,
    required this.confidenceScore,
    required this.anchorProductId,
    required this.anchorProductName,
    required this.peerCompanyId,
    required this.peerProductId,
    required this.matchType,
    required this.overallRelevanceScore,
    required this.rationale,
    required this.analystNote,
    required this.evidence,
  });

  final String comparisonId;
  final String status;
  final String confidenceLabel;
  final double confidenceScore;
  final String anchorProductId;
  final String anchorProductName;
  final String peerCompanyId;
  final String peerProductId;
  final String matchType;
  final double overallRelevanceScore;
  final List<String> rationale;
  final String analystNote;
  final List<EvidenceRecord> evidence;

  factory ReviewComparisonItem.fromJson(Map<String, dynamic> json) {
    return ReviewComparisonItem(
      comparisonId: json.string('comparison_id'),
      status: json.string('status'),
      confidenceLabel: json.string('confidence_label'),
      confidenceScore: json.doubleValue('confidence_score'),
      anchorProductId: json.string('anchor_product_id'),
      anchorProductName: json.string('anchor_product_name'),
      peerCompanyId: json.string('peer_company_id'),
      peerProductId: json.string('peer_product_id'),
      matchType: json.string('match_type'),
      overallRelevanceScore: json.doubleValue('overall_relevance_score'),
      rationale: json.stringList('rationale'),
      analystNote: json.string('analyst_note'),
      evidence: json.list('evidence').map(EvidenceRecord.fromJson).toList(),
    );
  }
}

class MatchChip {
  MatchChip({
    required this.comparisonId,
    required this.peerCompanyId,
    required this.peerProductId,
    required this.status,
    required this.confidenceLabel,
    required this.confidenceScore,
    required this.overallRelevanceScore,
  });

  final String comparisonId;
  final String peerCompanyId;
  final String peerProductId;
  final String status;
  final String confidenceLabel;
  final double confidenceScore;
  final double overallRelevanceScore;

  factory MatchChip.fromJson(Map<String, dynamic> json) {
    return MatchChip(
      comparisonId: json.string('comparison_id'),
      peerCompanyId: json.string('peer_company_id'),
      peerProductId: json.string('peer_product_id'),
      status: json.string('status'),
      confidenceLabel: json.string('confidence_label'),
      confidenceScore: json.doubleValue('confidence_score'),
      overallRelevanceScore: json.doubleValue('overall_relevance_score'),
    );
  }
}

class EvidenceRecord {
  EvidenceRecord({
    required this.sourceId,
    required this.claim,
    required this.sourceTitle,
    required this.sourceUrl,
    required this.sourceType,
    required this.sourceScope,
  });

  final String sourceId;
  final String claim;
  final String sourceTitle;
  final String sourceUrl;
  final String sourceType;
  final String sourceScope;

  factory EvidenceRecord.fromJson(Map<String, dynamic> json) {
    return EvidenceRecord(
      sourceId: json.string('source_id'),
      claim: json.string('claim'),
      sourceTitle: json.string('source_title'),
      sourceUrl: json.string('source_url'),
      sourceType: json.string('source_type'),
      sourceScope: json.string('source_scope'),
    );
  }
}

class SourceRecord {
  SourceRecord({
    required this.sourceId,
    required this.scope,
    required this.title,
    required this.type,
    required this.url,
    required this.date,
    required this.notes,
  });

  final String sourceId;
  final String scope;
  final String title;
  final String type;
  final String url;
  final String date;
  final String notes;

  factory SourceRecord.fromJson(Map<String, dynamic> json) {
    return SourceRecord(
      sourceId: json.string('source_id'),
      scope: json.string('scope'),
      title: json.string('title'),
      type: json.string('type'),
      url: json.string('url'),
      date: json.string('date'),
      notes: json.string('notes'),
    );
  }
}

class Methodology {
  Methodology({
    required this.goal,
    required this.status,
    required this.whatIsComplete,
    required this.whatStillRequiresHumanReview,
    required this.availableViews,
  });

  final String goal;
  final String status;
  final List<String> whatIsComplete;
  final List<String> whatStillRequiresHumanReview;
  final List<String> availableViews;

  factory Methodology.fromJson(Map<String, dynamic> json) {
    return Methodology(
      goal: json.string('goal'),
      status: json.string('status'),
      whatIsComplete: json.stringList('what_is_complete'),
      whatStillRequiresHumanReview: json.stringList(
        'what_still_requires_human_review',
      ),
      availableViews: json.stringList('available_views'),
    );
  }
}

extension JsonMapX on Map<String, dynamic> {
  String string(String key) => '${this[key] ?? ''}';

  int intValue(String key) {
    final value = this[key];
    if (value is int) {
      return value;
    }
    if (value is double) {
      return value.round();
    }
    return int.tryParse('$value') ?? 0;
  }

  double doubleValue(String key) {
    final value = this[key];
    if (value is double) {
      return value;
    }
    if (value is int) {
      return value.toDouble();
    }
    return double.tryParse('$value') ?? 0;
  }

  double? doubleOrNull(String key) {
    final value = this[key];
    if (value == null) {
      return null;
    }
    if (value is double) {
      return value;
    }
    if (value is int) {
      return value.toDouble();
    }
    return double.tryParse('$value');
  }

  bool boolValue(String key) {
    final value = this[key];
    if (value is bool) {
      return value;
    }
    return '$value'.toLowerCase() == 'true';
  }

  Map<String, dynamic> object(String key) {
    final value = this[key];
    if (value is Map<String, dynamic>) {
      return value;
    }
    if (value is Map) {
      return value.map(
        (dynamic mapKey, dynamic mapValue) => MapEntry('$mapKey', mapValue),
      );
    }
    return <String, dynamic>{};
  }

  List<Map<String, dynamic>> list(String key) {
    final value = this[key];
    if (value is! List) {
      return const <Map<String, dynamic>>[];
    }
    return value
        .whereType<Map>()
        .map(
          (Map entry) => entry.map(
            (dynamic entryKey, dynamic entryValue) =>
                MapEntry('$entryKey', entryValue),
          ),
        )
        .toList();
  }

  List<String> stringList(String key) {
    final value = this[key];
    if (value is! List) {
      return const <String>[];
    }
    return value.map((dynamic item) => '$item').toList();
  }

  Map<String, int> intMap(String key) {
    final raw = object(key);
    return raw.map(
      (String mapKey, dynamic mapValue) => MapEntry(
        mapKey,
        mapValue is int ? mapValue : int.tryParse('$mapValue') ?? 0,
      ),
    );
  }
}
