from django.utils import timezone
from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated

from ui.models import DoctorReview, ClinicReview, ReviewStatus
from ui.serializers import DoctorReviewSerializer, ClinicReviewSerializer


class DoctorReviewViewSet(viewsets.ModelViewSet):
    """ViewSet for managing doctor reviews."""
    queryset = DoctorReview.objects.select_related(
        'doctor__user', 'doctor__job_position__department', 'patient'
    ).all()
    serializer_class = DoctorReviewSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ('doctor', 'status', 'rating')
    search_fields = ('title', 'comment', 'reviewer_name')
    ordering_fields = ('created_at', 'rating', 'helpful_count')

    @action(detail=True, methods=['post'])
    def approve(self, request, pk=None):
        """Approve a review."""
        review = self.get_object()
        review.status = ReviewStatus.APPROVED
        review.save(update_fields=['status', 'updated_at'])
        return Response(self.get_serializer(review).data)

    @action(detail=True, methods=['post'])
    def flag(self, request, pk=None):
        """Flag a review for review."""
        review = self.get_object()
        review.status = ReviewStatus.FLAGGED
        review.save(update_fields=['status', 'updated_at'])
        return Response(self.get_serializer(review).data)

    @action(detail=True, methods=['post'])
    def unflag(self, request, pk=None):
        """Unflag a review."""
        review = self.get_object()
        review.status = ReviewStatus.APPROVED
        review.save(update_fields=['status', 'updated_at'])
        return Response(self.get_serializer(review).data)

    @action(detail=True, methods=['post'])
    def hide(self, request, pk=None):
        """Hide a review from public view."""
        review = self.get_object()
        review.status = ReviewStatus.HIDDEN
        review.save(update_fields=['status', 'updated_at'])
        return Response(self.get_serializer(review).data)

    @action(detail=True, methods=['post'])
    def unhide(self, request, pk=None):
        """Unhide a hidden review."""
        review = self.get_object()
        review.status = ReviewStatus.APPROVED
        review.save(update_fields=['status', 'updated_at'])
        return Response(self.get_serializer(review).data)

    @action(detail=True, methods=['post'])
    def respond(self, request, pk=None):
        """Add a response to a review."""
        review = self.get_object()
        response_text = request.data.get('response', '').strip()

        if not response_text:
            return Response(
                {'error': 'La respuesta no puede estar vacía'},
                status=status.HTTP_400_BAD_REQUEST
            )

        review.response = response_text
        review.response_date = timezone.now()
        review.responded_by = request.user
        if review.status == ReviewStatus.PENDING:
            review.status = ReviewStatus.APPROVED
        review.save(update_fields=['response', 'response_date', 'responded_by', 'status', 'updated_at'])
        return Response(self.get_serializer(review).data)

    @action(detail=True, methods=['post'])
    def helpful(self, request, pk=None):
        """Increment helpful count."""
        review = self.get_object()
        review.helpful_count += 1
        review.save(update_fields=['helpful_count', 'updated_at'])
        return Response({'helpful_count': review.helpful_count})

    @action(detail=False, methods=['get'])
    def pending(self, request):
        """Get reviews pending response."""
        queryset = self.get_queryset().filter(
            response=''
        ).exclude(status=ReviewStatus.HIDDEN)
        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data)

    @action(detail=False, methods=['get'])
    def stats(self, request):
        """Get review statistics."""
        from django.db.models import Avg, Count

        reviews = self.get_queryset().exclude(status=ReviewStatus.HIDDEN)
        total = reviews.count()
        avg_rating = reviews.aggregate(avg=Avg('rating'))['avg'] or 0

        rating_dist = {}
        for i in range(1, 6):
            count = reviews.filter(rating=i).count()
            rating_dist[str(i)] = {
                'count': count,
                'percentage': round((count / total * 100) if total > 0 else 0)
            }

        return Response({
            'total_reviews': total,
            'average_rating': round(avg_rating, 1),
            'rating_distribution': rating_dist,
            'pending_response': reviews.filter(response='').count(),
            'flagged': self.get_queryset().filter(status=ReviewStatus.FLAGGED).count(),
            'hidden': self.get_queryset().filter(status=ReviewStatus.HIDDEN).count(),
        })


class ClinicReviewViewSet(viewsets.ModelViewSet):
    """ViewSet for managing clinic/patient reviews."""
    queryset = ClinicReview.objects.select_related('patient').all()
    serializer_class = ClinicReviewSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ('status', 'rating', 'category', 'service_type')
    search_fields = ('title', 'comment', 'reviewer_name')
    ordering_fields = ('created_at', 'rating', 'helpful_count')

    @action(detail=True, methods=['post'], url_path='status')
    def change_status(self, request, pk=None):
        """Change review status."""
        review = self.get_object()
        new_status = request.data.get('status')
        if new_status not in [choice[0] for choice in ReviewStatus.choices]:
            return Response(
                {'error': 'Invalid status'},
                status=status.HTTP_400_BAD_REQUEST
            )
        review.status = new_status
        review.save(update_fields=['status', 'updated_at'])
        return Response(self.get_serializer(review).data)

    @action(detail=True, methods=['post'])
    def respond(self, request, pk=None):
        """Add a response to a clinic review."""
        review = self.get_object()
        response_text = request.data.get('response', '').strip()

        if not response_text:
            return Response(
                {'error': 'La respuesta no puede estar vacía'},
                status=status.HTTP_400_BAD_REQUEST
            )

        review.response = response_text
        review.response_date = timezone.now()
        review.responded_by = request.user
        if review.status == ReviewStatus.PENDING:
            review.status = ReviewStatus.APPROVED
        review.save(update_fields=['response', 'response_date', 'responded_by', 'status', 'updated_at'])
        return Response(self.get_serializer(review).data)

    @action(detail=True, methods=['post'])
    def helpful(self, request, pk=None):
        """Increment helpful count."""
        review = self.get_object()
        review.helpful_count += 1
        review.save(update_fields=['helpful_count', 'updated_at'])
        return Response({'helpful_count': review.helpful_count})
