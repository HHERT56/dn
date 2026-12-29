import json
import re
from urllib.parse import parse_qs, urlparse

from yt_dlp.extractor.udemy import UdemyCourseIE as _BaseUdemyCourseIE
from yt_dlp.extractor.udemy import UdemyIE as _BaseUdemyIE
from yt_dlp.utils import ExtractorError, traverse_obj

__all__ = ['UdemyIE', 'UdemyCourseIE']


class _UdemyFixMixin:
    def _extract_course_info(self, webpage, video_id):
        course_id = None
        for pattern in (
            r'udemy://discover\?courseId=(\d+)',
            r'\\"course\\"\s*:\s*\{\s*\\"id\\"\s*:\s*\\"(\d+)\\"',
            r'"course"\s*:\s*\{\s*"id"\s*:\s*"(\d+)"',
            r'data-course-id=["\'](\d+)',
            r'&quot;courseId&quot;\s*:\s*(\d+)',
            r'\\"courseId\\"\s*:\s*(\d+)',
        ):
            match = re.search(pattern, webpage)
            if match:
                course_id = match.group(1)
                break
        if not course_id:
            course_id = self._search_regex(
                [r'data-course-id=["\'](\d+)', r'&quot;courseId&quot;\s*:\s*(\d+)'],
                webpage, 'course id')
        title = (
            self._og_search_title(webpage, default=None)
            or self._html_search_regex(r'<title>([^<]+)', webpage, 'title', default=None))
        return course_id, title

    def _is_enrolled(self, course_id):
        try:
            self._download_json(
                f'https://www.udemy.com/api-2.0/courses/{course_id}/cached-subscriber-curriculum-items',
                course_id, 'Checking course enrollment', fatal=True,
                query={'page_size': '1', 'fields[lecture]': 'title'})
            return True
        except ExtractorError:
            return False

    def _enroll_course(self, base_url, webpage, course_id):
        if self._is_enrolled(course_id):
            return

        query = parse_qs(urlparse(base_url).query)
        coupon = (query.get('couponCode') or query.get('coupon') or [None])[0]
        api_url = f'https://www.udemy.com/api-2.0/course-landing-components/{course_id}/me/'
        query_args = {'components': 'purchase'}
        if coupon:
            query_args['components'] = 'purchase,redeem_coupon'
            query_args['couponCode'] = coupon
        try:
            data = self._download_json(
                api_url, course_id, 'Checking course price', fatal=False,
                query=query_args, headers={'Referer': base_url})
        except ExtractorError:
            data = None
        if not isinstance(data, dict):
            return super()._enroll_course(base_url, webpage, course_id)

        purchase = traverse_obj(data, ('purchase', 'data')) or {}
        pricing = purchase.get('pricing_result') or {}
        price = traverse_obj(pricing, ('price', 'amount'))
        price_text = traverse_obj(pricing, ('price', 'price_string')) or (
            f'{price}' if price is not None else 'unknown')
        discount = pricing.get('discount_percent')
        attempts = traverse_obj(data, ('redeem_coupon', 'discount_attempts')) or []
        coupon_status = next(
            (item.get('status') for item in attempts if isinstance(item, dict) and item.get('code') == coupon),
            None) if coupon else None

        free_coupon = bool(coupon) and coupon_status == 'applied' and discount == 100
        if price == 0 or free_coupon:
            if coupon and free_coupon:
                csrf_cookie = self._get_cookies('https://www.udemy.com/').get('csrftoken')
                csrf = csrf_cookie.value if csrf_cookie else ''
                payload = {
                    'checkout_environment': 'Marketplace',
                    'checkout_event': 'Submit',
                    'payment_info': {'method_id': '0', 'payment_method': 'free-method', 'payment_vendor': 'Free'},
                    'shopping_info': {
                        'items': [{
                            'buyable': {'id': str(course_id), 'type': 'course'},
                            'discountInfo': {'code': coupon},
                            'price': {'amount': 0, 'currency': traverse_obj(pricing, ('price', 'currency')) or 'USD'},
                        }],
                        'is_cart': True,
                    },
                }
                result = self._download_json(
                    'https://www.udemy.com/payment/checkout-submit/', course_id, 'Enrolling with coupon',
                    fatal=False, data=json.dumps(payload).encode('utf-8'),
                    headers={
                        'Accept': 'application/json',
                        'Content-Type': 'application/json',
                        'X-Requested-With': 'XMLHttpRequest',
                        'X-CSRF-Token': csrf,
                        'Origin': 'https://www.udemy.com',
                        'Referer': 'https://www.udemy.com/payment/checkout/',
                    })
                if not isinstance(result, dict) or result.get('status') != 'succeeded':
                    self.report_warning('Coupon enrollment did not confirm success; trying the free enrollment page.')
                    self._download_webpage(
                        f'https://www.udemy.com/course/subscribe/?courseId={course_id}',
                        course_id, 'Enrolling in the free course', fatal=False, headers={'Referer': base_url})
            else:
                self._download_webpage(
                    f'https://www.udemy.com/course/subscribe/?courseId={course_id}',
                    course_id, 'Enrolling in the free course', fatal=False, headers={'Referer': base_url})
            if self._is_enrolled(course_id):
                return

        if coupon:
            raise ExtractorError(
                f'Course {course_id} is not free with coupon {coupon}: price {price_text}'
                + (f', coupon {coupon_status}/{discount}% off' if discount is not None else '')
                + '. Purchase or enroll in it in your browser, then run the command again.',
                expected=True)
        if price is not None and price > 0:
            raise ExtractorError(
                f'Course {course_id} is paid ({price_text}). Purchase or enroll in it in your browser, then run the command again.',
                expected=True)
        return super()._enroll_course(base_url, webpage, course_id)


class UdemyIE(_UdemyFixMixin, _BaseUdemyIE):
    pass


class UdemyCourseIE(_UdemyFixMixin, _BaseUdemyCourseIE):
    pass
